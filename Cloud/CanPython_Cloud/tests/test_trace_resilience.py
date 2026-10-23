"""异常恢复、容量保留、单写锁和满容量Virtual CAN回归；不连接真实适配器。"""
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid
from app.storage.account_scope import account_scope
from app.storage.audit import LocalAuditStore
from app.storage.flash_snapshot import FlashAuditRequest
from app.storage.trace_recorder import TraceRecorder
from app.storage.trace_reader import task_detail
from app.storage.trace_policy import cleanup_traces
from app.gui.workers import OperationWorker
from tests.hex_fixture import write_hex
import struct

class TraceResilienceTests(unittest.TestCase):
    """全部写入临时目录，验证账户隔离后的真实持久化路径。"""
    def setUp(self):
        """准备真实DPAPI/SQLCipher环境和一个逻辑CAN连接。"""
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"CAN_UPGRADE_DATA_DIR":self.temp.name,"CAN_SIMULATION_FAST":"1"})
        self.env.start()
        self.scope = account_scope(SimpleNamespace(username="qa",account_id="qa-id"), "local")
        self.store = LocalAuditStore(scope=self.scope)
        self.session = self.store.start_session("Virtual CAN","virtual","CAN1",125000,"App",{},"qa")
        self.request = FlashAuditRequest(self.store.path,self.session,"qa","Virtual CAN","virtual",
                                        "CAN1",125000,self.scope.key,self.scope.owner_id)

    def tearDown(self):
        """确保句柄退出后才能删除临时数据库和锁文件。"""
        self.store.close()
        self.env.stop()
        self.temp.cleanup()

    def trace(self):
        """保存一条可供保留策略和恢复检查的完整轨迹。"""
        trace = TraceRecorder(self.request, str(uuid.uuid4()), "rollback")
        trace.step("回滚上一版本")
        trace.frame(0x600,b"\x17",1)
        trace.close(True)
        return trace.task_id

    def test_second_instance_cannot_recover_running_writer(self):
        """同账号并行实例被阻止，不会误中断第一个窗口尚在运行的任务。"""
        with self.assertRaisesRegex(ValueError,"另一个程序"):
            LocalAuditStore(scope=self.scope)

    def test_recovery_counts_committed_chunks_and_marks_incomplete(self):
        """崩溃后使用已提交块数恢复，不把缺失尾部的轨迹宣称完整。"""
        task_id = self.trace()
        self.store.connection.execute("UPDATE trace_tasks SET result='RUNNING',frame_count=0 WHERE task_id=?", (task_id,))
        self.store.connection.commit()
        self.store.close()
        self.store = LocalAuditStore(scope=self.scope)
        task = task_detail(self.store, task_id)
        self.assertEqual(task["result"],"INTERRUPTED")
        self.assertFalse(task["complete"])
        self.assertEqual(task["frame_count"],1)

    def test_retention_preserves_pending_cloud_and_keeps_summary(self):
        """30天成功明细到期后仅清理块；Cloud未补传任务不自动删除。"""
        task_id = self.trace()
        self.store.connection.execute("UPDATE trace_tasks SET started_at=? WHERE task_id=?",
                                      (time.time()-40*86400,task_id))
        self.store.connection.commit()
        cloud_scope = SimpleNamespace(namespace="cloud:test")
        with patch.object(self.store,"scope",cloud_scope):
            cleanup_traces(self.store)
        self.assertEqual(self.store.connection.execute("SELECT details_purged FROM trace_tasks WHERE task_id=?",
                                                      (task_id,)).fetchone()[0],0)
        cleanup_traces(self.store)
        self.assertEqual(self.store.connection.execute("SELECT result FROM trace_tasks WHERE task_id=?",
                                                      (task_id,)).fetchone()[0],"SUCCESS")
        self.assertFalse((self.scope.directory/"traces"/task_id/"frames.enc").exists())
        with self.assertRaisesRegex(ValueError,"摘要仍保留"):
            task_detail(self.store, task_id)

    def test_quota_stops_new_task_without_deleting_unsynced(self):
        """到达容量上限拒绝新操作，原记录与未同步明细仍保留。"""
        task_id = self.trace()
        self.store.connection.execute("UPDATE trace_chunks SET stored_bytes=2*1024*1024 WHERE task_id=?", (task_id,))
        self.store.connection.commit()
        with patch.dict(os.environ,{"CAN_AUDIT_TRACE_LIMIT_MB":"1"}):
            with self.assertRaisesRegex(ValueError,"上限"):
                self.trace()
        self.assertTrue((self.scope.directory/"traces"/task_id/"frames.enc").is_file())

    def test_connection_archive_is_independent_from_upgrade(self):
        """连接与断开单独归档，不能通过后续连接信息修改之前的烧录快照。"""
        self.store.finish_session(self.session,"用户断开")
        task = task_detail(self.store,self.session)
        self.assertEqual(task["operation"],"session")
        self.assertEqual([s["name"] for s in task["steps"]],["CAN连接","CAN断开"])
        self.assertEqual(task["context"]["session"]["channel"],"CAN1")

    def test_full_capacity_virtual_flash_keeps_complete_trace(self):
        """44KiB固件走真实收发/认证/确认流程，验证逐帧采集不会漏掉数据帧。"""
        image = bytearray(b"\xff" * (44*1024))
        struct.pack_into("<II",image,0,0x20005000,0x08008101)
        from app.domain.protocol import APP_VERSION_DESCRIPTOR_MAGIC, APP_VERSION_DESCRIPTOR_TRAILER
        struct.pack_into("<IIII",image,32,APP_VERSION_DESCRIPTOR_MAGIC,1000002,
                         ~1000002 & 0xffffffff,APP_VERSION_DESCRIPTOR_TRAILER)
        firmware = Path(self.temp.name)/"full.hex"
        write_hex(firmware,image)
        errors, records = [], []
        worker = OperationWorker("flash","virtual","CAN1",125000,str(firmware),self.request,
                                 authorization_check=lambda op: None)
        worker.failed.connect(errors.append)
        worker.audit_started.connect(records.append)
        worker.run()
        self.assertEqual(errors,[])
        self.assertEqual(len(records),1)
        task = task_detail(self.store,records[0]["upgrade_id"])
        self.assertEqual(task["result"],"SUCCESS")
        self.assertTrue(task["complete"],task["capture_error"])
        self.assertGreater(task["frame_count"],2*(44*1024//4))
        self.assertEqual(sum(c["frame_count"] for c in task["chunks"]),task["frame_count"])
        # 每次操作一个文件，而非每个CAN帧或每个刷新周期一个小文件。
        self.assertEqual(len(list((self.scope.directory/"traces"/task["task_id"]).glob("*.enc"))),1)

if __name__=="__main__":
    unittest.main()
