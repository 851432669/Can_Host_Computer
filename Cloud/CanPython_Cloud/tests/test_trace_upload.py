"""Cloud轨迹补传只传缺块，不把本机密钥、DPAPI封装或别人的任务带给服务器。"""
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import uuid
from app.storage.account_scope import account_scope
from app.storage.audit import LocalAuditStore
from app.storage.flash_snapshot import FlashAuditRequest
from app.storage.trace_recorder import TraceRecorder
from app.sync.trace_upload import upload_trace

class TraceUploadTests(unittest.TestCase):
    """使用真实加密磁盘与模拟HTTP边界，不连接公网服务器。"""
    def test_retry_skips_acknowledged_chunks(self):
        """第一次中断，第二次只补传缺块；服务端确认后才标记本机已同步。"""
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{"CAN_UPGRADE_DATA_DIR":folder}):
            scope = account_scope(SimpleNamespace(username="Alice",account_id="alice-id"),"cloud","https://test")
            store = LocalAuditStore(scope=scope)
            try:
                session = store.start_session("PEAK PCAN","pcan","CAN1",125000,"App",{},"Alice")
                request = FlashAuditRequest(store.path,session,"Alice","PEAK PCAN","pcan","CAN1",
                                            125000,scope.key,scope.owner_id)
                task_id = str(uuid.uuid4())
                trace = TraceRecorder(request,task_id,"flash",{"channel":"CAN1","backend":"pcan"})
                for number in range(2000):
                    trace.frame(0x600,number.to_bytes(8,"little"),1)
                self.assertEqual(trace.close(True),"")
                self.assertGreater(store.connection.execute("SELECT COUNT(*) FROM trace_chunks").fetchone()[0],1)
                received, attempts = set(), []
                interrupted = [False]

                def request_api(path, payload, token):
                    """模拟服务器已接收块清单，不依赖客户端的队列状态猜测。"""
                    self.assertEqual(token,"test-token")
                    self.assertNotIn(scope.key.hex(),str(payload))
                    if path.endswith("/manifest"):
                        self.assertEqual(payload["operator_public_id"],scope.account_id)
                        return {"received_sequences":list(received)}
                    if "/chunks/" in path:
                        sequence = int(path.rsplit("/",1)[1])
                        attempts.append(sequence)
                        if sequence == 1 and not interrupted[0]:
                            interrupted[0] = True
                            raise OSError("模拟网络中断")
                        received.add(sequence)
                    return {"received":True}

                api = SimpleNamespace(_request=request_api)
                with self.assertRaises(OSError):
                    upload_trace(scope,api,"test-token",{"task_id":task_id})
                self.assertEqual(store.connection.execute("SELECT synced FROM trace_tasks WHERE task_id=?",
                                                          (task_id,)).fetchone()[0],0)
                upload_trace(scope,api,"test-token",{"task_id":task_id})
                self.assertEqual(attempts.count(0),1)
                self.assertEqual(store.connection.execute("SELECT synced FROM trace_tasks WHERE task_id=?",
                                                          (task_id,)).fetchone()[0],1)
            finally:
                store.close()

if __name__ == "__main__":
    unittest.main()
