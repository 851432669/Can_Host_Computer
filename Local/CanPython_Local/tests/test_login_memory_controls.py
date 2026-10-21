"""可复用登录记忆控件；仅验证回填、密码清理，不启动认证或网络。"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QLineEdit
from app.gui.login_memory import LoginMemory
from app.preferences.login_store import LoginPreferences


class LoginMemoryControlTests(unittest.TestCase):
    """两个分发版本运行同一组界面控制用例。"""

    @classmethod
    def setUpClass(cls):
        """复用唯一Qt应用，测试不弹出真实窗口。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """临时目录隔离真实账号；密码框仍使用Password显示模式。"""
        self.directory = tempfile.TemporaryDirectory()
        self.store = LoginPreferences(Path(self.directory.name) / "login.json", "ui-test")
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)

    def tearDown(self):
        """回收控件及测试偏好。"""
        self.username.deleteLater()
        self.password.deleteLater()
        self.directory.cleanup()

    def test_do_not_persist_unverified_inputs(self):
        """仅输入或勾选不会保存密码；账号默认只在成功回调时落盘。"""
        memory = LoginMemory(self.username, self.password, self.store)
        self.username.setText("Alice")
        self.password.setText("unverified-secret")
        memory.checkbox.setChecked(True)
        self.assertFalse(self.store.path.exists())
        memory.checkbox.setChecked(False)
        memory.authenticated("Alice", "verified-secret")
        saved = self.store.load()
        self.assertEqual(saved.username, "Alice")
        self.assertEqual(saved.password, "")
        self.assertEqual(self.password.echoMode(), QLineEdit.EchoMode.Password)

    @unittest.skipUnless(os.name == "nt", "DPAPI只用于Windows")
    def test_restore_uncheck_and_switch_account(self):
        """新窗口恢复已验证密码；取消记忆立即删除密文，换账号清空输入。"""
        self.store.save("Alice", "verified-secret", True)
        memory = LoginMemory(self.username, self.password, self.store)
        self.assertEqual(self.username.text(), "Alice")
        self.assertEqual(self.password.text(), "verified-secret")
        self.assertTrue(memory.checkbox.isChecked())
        memory.checkbox.setChecked(False)
        self.assertEqual(self.store.load().password, "")
        memory.checkbox.setChecked(True)
        memory.authenticated("Alice", "verified-secret")
        self.username.setText("Bob")
        self.assertEqual(self.password.text(), "")
        self.assertFalse(memory.checkbox.isChecked())
        self.assertEqual(self.store.load().password, "")

    def test_preferences_write_failure_does_not_fail_authentication(self):
        """只读目录只影响偏好保存，不得把认证成功变成登录失败。"""
        memory = LoginMemory(self.username, self.password, self.store)
        with patch.object(self.store, "save", side_effect=OSError("readonly")):
            memory.authenticated("Alice", "verified-secret")
        self.assertIn("未保存", memory.checkbox.toolTip())


if __name__ == "__main__":
    unittest.main()

