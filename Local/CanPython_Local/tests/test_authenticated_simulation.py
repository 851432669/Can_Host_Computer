"""真实本地授权服务到 Virtual CAN 的端到端回归，不使用无条件放行授权替身。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest.mock import patch
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from app.gui.popovers import PopoverMessageBox as QMessageBox
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from app.gui.main_window import MainWindow
from app.domain.protocol import APP_VERSION_DESCRIPTOR_MAGIC, APP_VERSION_DESCRIPTOR_TRAILER
from tests.auth_fixture import TestIssuer
from tests.hex_fixture import write_hex


class AuthenticatedSimulationTests(unittest.TestCase):
    def test_signed_login_flash_then_tampered_authorization_blocks_before_can(self):
        """正式登录会话可烧录；登录后篡改权限，下一任务在打开 CAN 前被拒绝。"""
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,
                {"CAN_UPGRADE_DATA_DIR": folder, "CAN_SIMULATION_FAST": "1"}):
            root = Path(folder)
            service = LocalAuthorizationService(LocalAuthStore(root / "auth.db"))
            issuer = TestIssuer(root, service)
            window = None
            try:
                with patch("app.auth.crypto.load_public_key", return_value=issuer.key.public_key()):
                    file, _ = issuer.issue(role="ADMIN")
                    _, session = service.import_authorization(file)
                    window = MainWindow(session, auth_service=service)
                    window._poll_timer.stop()
                    window._countdown_timer.stop()
                    image = bytearray(b"\xff" * 4096)
                    struct.pack_into("<II", image, 0, 0x20005000, 0x08008101)
                    struct.pack_into("<IIII", image, 32, APP_VERSION_DESCRIPTOR_MAGIC,
                                     1000002, ~1000002 & 0xffffffff, APP_VERSION_DESCRIPTOR_TRAILER)
                    firmware = root / "signed-user-test.hex"
                    write_hex(firmware, image)

                    def settle():
                        """等待真实后台工作线程和 Qt 退出通知，不用固定睡眠代替完成状态。"""
                        deadline = time.monotonic() + 15
                        while window._operation_running and time.monotonic() < deadline:
                            QTest.qWait(20)
                        app.processEvents()
                        QTest.qWait(100)
                        window._poll_timer.stop()
                        self.assertFalse(window.can_task_running())

                    window.interface.setCurrentText("Virtual CAN")
                    window.connect_can()
                    settle()
                    window.firmware.setText(str(firmware))
                    with patch.object(QMessageBox, "critical") as error:
                        window.start_operation("flash")
                        settle()
                        error.assert_not_called()
                    self.assertEqual(window.progress_bar.value(), 100)
                    self.assertIn("烧录完成", window.log.toPlainText())
                    with service.store.connection:
                        service.store.connection.execute("UPDATE local_users SET role='USER' WHERE username='qa'")
                    with patch.object(QMessageBox, "critical") as error, \
                            patch("app.gui.workers.CanBootHost") as can_factory:
                        window.start_operation("flash")
                        settle()
                        error.assert_called_once()
                        can_factory.assert_not_called()
                    count = window._audit_store.connection.execute("SELECT COUNT(*) FROM upgrade_records").fetchone()[0]
                    self.assertEqual(count, 1)
            finally:
                if window is not None:
                    window.close()
                    app.processEvents()
                service.close()


if __name__ == "__main__":
    unittest.main()
