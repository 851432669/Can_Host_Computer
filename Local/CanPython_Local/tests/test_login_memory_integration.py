"""Local真实登录窗口的账号记忆、可选密码及授权文件登录回归。"""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from app.gui.popovers import PopoverMessageBox as QMessageBox
from app.gui.login_window import LoginWindow


class LocalLoginMemoryTests(unittest.TestCase):
    """仅将认证服务替换为明确结果，不绕过生产登录逻辑。"""

    @classmethod
    def setUpClass(cls):
        """不创建真实登录窗口或读取正式账号。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """每个用例使用独立账号目录和回调。"""
        self.folder = tempfile.TemporaryDirectory()
        self.session = SimpleNamespace(username="Alice")
        self.service = SimpleNamespace(
            store=SimpleNamespace(path=Path(self.folder.name) / "local_auth.db"),
            login=Mock(return_value=self.session),
            import_authorization=Mock(return_value=("REGISTER", self.session)))
        self.callback = Mock()
        self.windows = []

    def tearDown(self):
        """释放所有窗口，保持正式账号目录不变。"""
        for window in self.windows:
            window.close()
        self.folder.cleanup()

    def _window(self):
        """通过正式窗口初始化及偏好路径组装。"""
        window = LoginWindow(self.service, self.callback, Path("missing.ico"))
        self.windows.append(window)
        return window

    def test_success_remembers_account_failure_does_not_replace_it(self):
        """成功后记住账号；失败尝试不能覆盖上次成功账号。"""
        first = self._window()
        first.login_username.setText("Alice")
        first.login_password.setText("verified-password")
        first.login()
        self.callback.assert_called_once_with(self.session)
        self.assertEqual(self._window().login_username.text(), "Alice")
        first.login_username.setText("Bob")
        first.login_password.setText("invalid-password")
        self.service.login.side_effect = ValueError("登录失败")
        with patch.object(QMessageBox, "warning"):
            first.login()
        again = self._window()
        self.assertEqual(again.login_username.text(), "Alice")
        self.assertEqual(again.login_password.text(), "")

    @unittest.skipUnless(os.name == "nt", "DPAPI只用于Windows")
    def test_password_recall_still_calls_authentication_service(self):
        """记住密码只回填，不会自动登录或跳过原服务校验。"""
        first = self._window()
        first.login_username.setText("Alice")
        first.login_password.setText("verified-password")
        first.remember_password.setChecked(True)
        first.login()
        second = self._window()
        self.assertEqual(second.login_password.text(), "verified-password")
        self.assertTrue(second.remember_password.isChecked())
        self.callback.reset_mock()
        self.service.login.reset_mock()
        self.service.login.side_effect = ValueError("授权已过期")
        with patch.object(QMessageBox, "warning"):
            second.login()
        self.service.login.assert_called_once_with("Alice", "verified-password")
        self.callback.assert_not_called()

    def test_authorization_import_does_not_store_unverified_password(self):
        """免密码授权文件没有验证输入框密码，只能持久记账号。"""
        window = self._window()
        window.login_username.setText("Alice")
        window.login_password.setText("not-verified-by-import")
        window.remember_password.setChecked(True)
        with patch("app.gui.login_window.QFileDialog.getOpenFileName",
                   return_value=("request.canauth.json", "")), patch.object(QMessageBox, "information"):
            window.import_authorization()
        saved = window._login_memory.store.load()
        self.assertEqual(saved.username, "Alice")
        self.assertEqual(saved.password, "")


if __name__ == "__main__":
    unittest.main()

