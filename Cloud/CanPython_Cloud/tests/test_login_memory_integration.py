"""Cloud真实登录窗口偏好接线回归；在线/离线认证服务仍为唯一准入。"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from app.cloud_auth.service import CloudAuthenticationService
from app.gui.cloud_login_window import CloudLoginWindow


class CloudLoginMemoryTests(unittest.TestCase):
    """使用隔离服务目录及模拟认证结果，不向公网发送测试请求。"""

    @classmethod
    def setUpClass(cls):
        """复用Qt应用，不操作正式登录窗口。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """创建私有目录供许可证及偏好路径使用；不会更改正式凭据。"""
        self.folder = tempfile.TemporaryDirectory()
        self.service = CloudAuthenticationService(
            server_url="http://127.0.0.1:8080", data_dir=Path(self.folder.name))
        self.session = SimpleNamespace(username="Alice")
        self.callback = Mock()
        self.windows = []

    def tearDown(self):
        """关闭窗口及服务后台组件后再删除测试目录。"""
        for window in self.windows:
            window.close()
        self.service.close()
        self.folder.cleanup()

    def _window(self):
        """由正式窗口组装偏好，验证服务器隔离路径。"""
        window = CloudLoginWindow(self.service, self.callback, Path("missing.ico"))
        self.windows.append(window)
        return window

    def test_legacy_username_is_migrated_without_password(self):
        """升级版本后仍能回填旧账号文件，不从中读取任何密码。"""
        path = Path(self.folder.name) / "remembered_account.json"
        path.write_text(json.dumps({"username": "Alice"}), encoding="utf-8")
        window = self._window()
        self.assertEqual(window.username.text(), "Alice")
        self.assertEqual(window.password.text(), "")
        self.assertFalse(window.remember_password.isChecked())

    @unittest.skipUnless(os.name == "nt", "DPAPI只用于Windows")
    def test_offline_login_recalls_password_but_still_checks_authorization(self):
        """离线成功才保存，恢复输入后仍由服务验证许可证与密码。"""
        first = self._window()
        first.username.setText("Alice")
        first.password.setText("verified-password")
        first.remember_password.setChecked(True)
        self.service.offline_login = Mock(return_value=self.session)
        first.offline_login()
        second = self._window()
        self.assertEqual(second.username.text(), "Alice")
        self.assertEqual(second.password.text(), "verified-password")
        self.callback.reset_mock()
        self.service.offline_login = Mock(side_effect=ValueError("授权已中止"))
        with patch("app.gui.cloud_login_window.show_notice"):
            second.offline_login()
        self.service.offline_login.assert_called_once_with("Alice", "verified-password")
        self.callback.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "DPAPI只用于Windows")
    def test_online_result_remembers_submitted_not_later_edited_password(self):
        """服务器后台返回后只保存实际提交并通过校验的密码。"""
        window = self._window()
        window.username.setText("Alice")
        window.password.setText("later-unverified-edit")
        window.remember_password.setChecked(True)
        window._submitted_login = ("Alice", "verified-submitted-password")
        window._online_login_succeeded(self.session)
        self.assertEqual(window._login_memory.store.load().password, "verified-submitted-password")
        self.callback.assert_called_once_with(self.session)

    def test_password_reset_clears_cached_secret(self):
        """网页审核后密码更新，旧的记忆密码必须清除，不影响账号及许可证。"""
        window = self._window()
        window._login_memory.store.save("Alice", "old-password", True)
        self.service.complete_password_reset = Mock(return_value={})
        window.reset_password.setText("new-password")
        window.reset_confirm.setText("new-password")
        with patch("app.gui.cloud_login_window.show_notice"):
            window.complete_password_reset()
        self.assertEqual(window._login_memory.store.load().username, "Alice")
        self.assertEqual(window._login_memory.store.load().password, "")


if __name__ == "__main__":
    unittest.main()

