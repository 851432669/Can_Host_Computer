"""账号隔离、加密磁盘、逐帧留存、导出完整性和旧历史只读回归；仅用临时目录。"""
import inspect
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zipfile
import can
from cryptography.exceptions import InvalidTag
from app.storage.account_scope import account_scope
from app.storage.audit import LocalAuditStore
from app.storage.flash_snapshot import FlashAuditRequest
from app.storage.trace_recorder import TraceRecorder
from app.storage.trace_reader import task_detail, iter_frames
from app.storage.trace_export import export_bundle
from app.storage.trace_codec import seal, unseal

class EncryptedAuditTests(unittest.TestCase):
    """生产连接路径使用真实DPAPI和SQLCipher，绝不读取用户已有数据库。"""
    def setUp(self):
        """建立隔离环境，测试期间所有密钥/日志均在临时目录。"""
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"CAN_UPGRADE_DATA_DIR": self.temp.name})
        self.env.start()
        self.stores = []

    def tearDown(self):
        """先关闭全部SQLite句柄，再删除测试临时目录。"""
        for store in self.stores:
            store.close()
        self.env.stop()
        self.temp.cleanup()

    def scope(self, name="Alice", edition="local", server=""):
        """同账号ID不依赖密码；不同版本和服务器必须创建不同存储域。"""
        return account_scope(SimpleNamespace(username=name, account_id="id-"+name.casefold()), edition, server)

    def store(self, scope):
        """集中登记句柄，测试失败时也不遗留文件锁。"""
        store = LocalAuditStore(scope=scope)
        self.stores.append(store)
        return store

    def query(self, store):
        """兼容Local和Cloud对外查询签名，均须只返回当前账号。"""
        if "operator_username" in inspect.signature(store.query_usage_logs).parameters:
            return store.query_usage_logs(store.scope.username)
        return store.query_usage_logs()

    def record(self, store, success=True):
        """写入一条含设备信息的任务并关联真实加密轨迹。"""
        name = store.scope.username
        session = store.start_session("PEAK PCAN", "pcan", "CAN1", 125000,
                                     "App 模式", {"uid":"00112233445566778899AABB"}, name)
        identifier = store.start_upgrade(session, {"firmware_file_name":name+".hex"}, name)
        request = FlashAuditRequest(store.path, session, name, "PEAK PCAN", "pcan",
                                    "CAN1", 125000, store.scope.key, store.scope.owner_id)
        trace = TraceRecorder(request, identifier, "flash", {"channel":"CAN1","bitrate":125000})
        trace.step("传输固件")
        trace.frame(0x600, b"\x01\x02\x03", 1)
        trace.frame(0x601, b"\x05\x00", 0)
        trace.step("等待App确认" if success else "CAN发送失败", "" if success else "总线断开")
        self.assertEqual(trace.close(success, "" if success else "总线断开"), "")
        store.finish_upgrade(identifier, success, "" if success else "总线断开", 1.234 if success else None)
        return identifier

    def test_account_keys_and_namespaces_are_independent(self):
        """账号/Local/Cloud/服务器四个维度隔离，同账号重启仍可解密。"""
        a = self.scope()
        self.assertEqual(a.key, self.scope("ALICE").key)
        self.assertEqual(a.directory, self.scope("ALICE").directory)
        for other in (self.scope("Bob"), self.scope(edition="cloud",server="https://one"),
                      self.scope(edition="cloud",server="https://two")):
            self.assertNotEqual(a.directory, other.directory)
            self.assertNotEqual(a.key, other.key)
        self.assertNotIn(a.key, (a.directory/"key.dpapi").read_bytes())

    def test_files_are_encrypted_and_other_account_cannot_read(self):
        """主库/WAL/块不出现原始敏感内容，普通sqlite无法查询。"""
        a, b = self.store(self.scope()), self.store(self.scope("Bob"))
        identifier = self.record(a)
        self.assertEqual(self.query(b)["total"], 0)
        with self.assertRaises(ValueError):
            task_detail(b, identifier)
        for path in a.scope.directory.rglob("*"):
            if path.is_file() and path.name != "writer.lock":
                content = path.read_bytes()
                self.assertNotIn(b"00112233445566778899AABB", content)
                self.assertNotIn(b"Alice.hex", content)
        db = sqlite3.connect(a.path)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("SELECT * FROM upgrade_records").fetchall()
        finally:
            db.close()

    def test_asc_export_roundtrip_and_failure_detail(self):
        """失败耗时显示文字，真实帧/方向和失败步骤可从诊断包读取。"""
        a = self.store(self.scope())
        identifier = self.record(a, False)
        self.assertEqual(self.query(a)["rows"][0]["duration_seconds"], "失败")
        self.assertIsNone(a.connection.execute("SELECT duration_seconds FROM upgrade_records").fetchone()[0])
        task = task_detail(a, identifier)
        self.assertTrue(task["complete"])
        self.assertEqual(task["failure_step"], "CAN发送失败")
        path = export_bundle(a, identifier, Path(self.temp.name)/"export.zip")
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(set(archive.namelist()), {"summary.json","steps.csv","can.asc","README.txt"})
            messages = list(can.ASCReader(io.StringIO(archive.read("can.asc").decode())))
            self.assertEqual([m.arbitration_id for m in messages], [0x600,0x601])
            self.assertEqual([m.is_rx for m in messages], [False, True])
            self.assertEqual(bytes(messages[0].data), b"\x01\x02\x03")
            self.assertIn("总线断开", archive.read("steps.csv").decode("utf-8-sig"))
            self.assertIn("不包含密码", archive.read("README.txt").decode())

    def test_corrupt_chunk_and_wrong_context_are_rejected(self):
        """篡改、跨任务替换都不能导出被误认为有效的记录。"""
        a = self.store(self.scope())
        identifier = self.record(a)
        blob = seal(a.scope.key, b"test", "one")
        with self.assertRaises(InvalidTag):
            unseal(a.scope.key, blob, "two")
        path = next((a.scope.directory/"traces"/identifier).glob("*.enc"))
        with path.open("r+b") as stream:
            stream.seek(14)
            stream.write(b"\xFF\xFF")
        target = Path(self.temp.name)/"bad.zip"
        with self.assertRaises(ValueError):
            export_bundle(a, identifier, target)
        self.assertFalse(target.exists())

    def test_old_history_is_readonly_and_not_reassigned(self):
        """旧库保留原行，按账号只读显示；不补造任何报文或设备信息。"""
        path = Path(self.temp.name)/"upgrade_history.db"
        legacy = LocalAuditStore(path)
        try:
            session = legacy.start_session("PEAK PCAN","pcan","CAN1",125000,"App",{}, "Alice")
            identifier = legacy.start_upgrade(session, {"firmware_file_name":"old.hex"}, "Alice")
            legacy.finish_upgrade(identifier, True, elapsed_seconds=1)
            before = legacy.connection.execute("SELECT * FROM upgrade_records").fetchall()
        finally:
            legacy.close()
        a, b = self.store(self.scope()), self.store(self.scope("Bob"))
        self.assertEqual(self.query(a)["rows"][0]["firmware"], "old.hex")
        self.assertEqual(self.query(b)["total"], 0)
        with self.assertRaises(ValueError):
            task_detail(a, identifier)
        db = sqlite3.connect(path)
        try:
            self.assertEqual(before, db.execute("SELECT * FROM upgrade_records").fetchall())
        finally:
            db.close()

    def test_cloud_outbox_uses_current_scope_only(self):
        """切换账号不读取旧共享队列，且新队列payload不是明文SQLite。"""
        try:
            from app.sync.outbox import CloudOutbox
        except ImportError:
            self.skipTest("Local没有服务器补传模块")
        a, b = self.scope(edition="cloud"), self.scope("Bob",edition="cloud")
        first, second = CloudOutbox(scope=a), CloudOutbox(scope=b)
        try:
            first.enqueue("one","TRACE_DATA",{"task_id":"alice-task"})
            self.assertEqual(second.pending(), [])
            self.assertEqual(first.pending()[0]["payload"]["task_id"], "alice-task")
            self.assertNotIn(b"alice-task", first.path.read_bytes())
        finally:
            first.close()
            second.close()

if __name__ == "__main__":
    unittest.main()
