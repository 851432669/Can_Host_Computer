"""云端登录窗口结构回归测试。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QPushButton

from app.cloud_auth.service import CloudAuthenticationService
from app.gui.cloud_login_window import CloudLoginWindow
from app.gui.animated_background import AnimatedGradientWidget


class CloudLoginUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_login_actions_are_compact_buttons(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            window = CloudLoginWindow(service, lambda _session: None, Path("missing.png"))
            texts = {button.text() for button in window.findChildren(QPushButton)}
            self.assertTrue({
                "在线登录", "离线登录", "注册账号", "忘记密码",
                "下载许可证", "导入许可证",
            }.issubset(texts))
            self.assertEqual(window.pages.count(), 3)
            self.assertEqual((window.width(), window.height()), (410, 590))
            self.assertTrue(window.windowFlags() & Qt.WindowType.FramelessWindowHint)
            self.assertIsInstance(window.centralWidget(), AnimatedGradientWidget)
            window.close()

    def test_production_hides_connection_hint(self) -> None:
        """正式环境不显示冗余的当前连接提示。"""
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(
                server_url="https://cantestwisdom.abrdns.com",
                data_dir=Path(folder),
            )
            window = CloudLoginWindow(service, lambda _session: None, Path("missing.png"))
            self.assertNotIn("当前连接", window.registration_status.text())
            window.close()

    def test_local_environment_keeps_connection_hint(self) -> None:
        """本地测试环境必须明确显示连接目标，避免误认为正式服务器。"""
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(
                server_url="http://127.0.0.1:8080", data_dir=Path(folder)
            )
            window = CloudLoginWindow(service, lambda _session: None, Path("missing.png"))
            self.assertIn("当前连接：本地测试服务器", window.registration_status.text())
            window.close()

    def test_submitted_status_does_not_expose_application_id(self) -> None:
        """注册和密码重置申请只显示用户可理解的审核提示。"""
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            service.apply_registration = lambda *_args: type(
                "Pending", (), {"application_id": "secret-registration-id"}
            )()
            service.apply_password_reset = lambda *_args: type(
                "Pending", (), {"application_id": "secret-reset-id"}
            )()
            window = CloudLoginWindow(service, lambda _session: None, Path("missing.png"))
            window.register_username.setText("tester")
            window.register_name.setText("测试员")
            window.register_password.setText("password")
            window.register_confirm.setText("password")
            with patch("app.gui.cloud_login_window.show_notice"):
                window.register()
            self.assertEqual(window.registration_status.text(), "申请已提交，等待管理员审核。")
            self.assertNotIn("secret-registration-id", window.registration_status.text())

            window.reset_username.setText("tester")
            with patch("app.gui.cloud_login_window.show_notice"):
                window.apply_password_reset()
            self.assertEqual(window.reset_status.text(), "申请已提交，等待管理员审核。")
            self.assertNotIn("secret-reset-id", window.reset_status.text())
            window.close()


if __name__ == "__main__":
    unittest.main()
