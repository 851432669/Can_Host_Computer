"""仅在临时目录生成真实SQLCipher/DPAPI数据，不使用用户历史或真实CAN。"""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "Local/CanPython_Local"))
sys.path.insert(0, str(ROOT.parents[1] / "Local/LocalAuthAdmin"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.storage.account_scope import account_scope
from app.storage.audit import LocalAuditStore
from app.storage.flash_snapshot import FlashAuditRequest, append_flash_record
from app.storage.trace_recorder import TraceRecorder

class AuditFixture:
    """每个测试独立账号/库/锁；先关闭全部读写句柄，再清理临时数据。"""

    def setUp(self):
        """生成含不可变设备快照、步骤、收发帧的烧录记录。"""
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"CAN_UPGRADE_DATA_DIR": self.temp.name})
        self.env.start()
        self.vault = patch("viewer.key_controls.load_recovery_key", side_effect=ValueError("测试不读生产凭据"))
        self.vault.start()
        self.store_patches = [patch("admin_tool.issuance_database.load_store_key", return_value=b"T" * 32),
            patch("admin_tool.issuance_database.known_database", return_value=False),
            patch("admin_tool.issuance_database.remember_database")]
        for mock in self.store_patches:
            mock.start()
        self.scope = account_scope(SimpleNamespace(username="查看器测试", account_id="viewer-test"), "local")
        self.store = LocalAuditStore(scope=self.scope)
        info = {"uid":"00112233445566778899AABB", "flash_kb":128,
                "hardware_major":1, "hardware_minor":0, "protocol_version":1, "app_version_code":1000000}
        self.session = self.store.start_session("PEAK PCAN", "pcan", "PCAN_USBBUS1",
            125000, "App 模式", info, self.scope.username)
        self.request = FlashAuditRequest(self.store.path, self.session, self.scope.username,
            "PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000, self.scope.key, self.scope.owner_id)
        self.task_id = append_flash_record(self.request, "App 模式", info,
            {"firmware_file_name":"sample_100%.hex", "firmware_file_size":4096})
        trace = TraceRecorder(self.request, self.task_id, "flash",
            {"session_id":self.session, "channel":"PCAN_USBBUS1", "bitrate":125000,
             "firmware":{"firmware_file_name":"sample_100%.hex", "firmware_file_size":4096}})
        trace.step("传输固件")
        for index in range(450):
            trace.frame(0x600 if index%2 else 0x580, bytes([index%256]), index%2)
        trace.step("等待App确认")
        assert trace.close(True) == ""
        self.store.finish_upgrade(self.task_id, True, "", 1.25)
        self.readers = []

    def reader(self):
        """登记只读连接，避免Windows测试结束时被残留句柄锁住。"""
        from viewer.repository import AuditReader
        reader = AuditReader(self.store.path)
        self.readers.append(reader)
        return reader

    def tearDown(self):
        """不会删除任何用户数据，只清理本测试创建的临时目录。"""
        for reader in self.readers:
            reader.close()
        self.store.close()
        self.vault.stop()
        for mock in reversed(self.store_patches):
            mock.stop()
        self.env.stop()
        self.temp.cleanup()
