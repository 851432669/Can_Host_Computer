"""登录偏好安全回归：密文、本机上下文、取消记忆及损坏降级。"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.preferences.login_store import LoginPreferences
from app.preferences.paths import login_preferences


class LoginPreferenceTests(unittest.TestCase):
    """只使用临时文件及测试密码，不读取真实账号或许可证。"""

    def setUp(self):
        """每项测试独立偏好路径，不共享Windows用户目录数据。"""
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "remember.json"
        self.store = LoginPreferences(self.path, "test-local")

    def tearDown(self):
        """释放本次测试文件，不删除用户数据。"""
        self.directory.cleanup()

    def test_username_is_always_remembered_without_password_by_default(self):
        """默认不记密码；成功账号可跨存储实例持久回填。"""
        self.store.save(" Alice ", "test-secret-用户名之外")
        saved = LoginPreferences(self.path, "test-local").load()
        self.assertEqual(saved.username, "Alice")
        self.assertEqual(saved.password, "")
        self.assertFalse(saved.remember_password)
        self.assertNotIn("test-secret", self.path.read_text(encoding="utf-8"))

    @unittest.skipUnless(os.name == "nt", "DPAPI只用于Windows")
    def test_dpapi_round_trip_and_no_plaintext(self):
        """主动勾选才存密文；正确的Windows用户与环境可恢复。"""
        secret = "测试密码_NotStoredInPlaintext_123"
        self.assertEqual(self.store.save("Alice", secret, True), "")
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn(secret, raw)
        self.assertNotIn('"password"', raw)
        saved = LoginPreferences(self.path, "test-local").load()
        self.assertEqual(saved.password, secret)
        self.assertTrue(saved.remember_password)
        self.assertEqual(saved.username, "Alice")

    @unittest.skipUnless(os.name == "nt", "DPAPI只用于Windows")
    def test_account_and_namespace_cannot_reuse_other_secret(self):
        """篡改外层账号或更换服务器/版本上下文，都不能拿到原账号密码。"""
        self.store.save("Alice", "sample-secret", True)
        other = LoginPreferences(self.path, "different-server")
        self.assertEqual(other.load().password, "")
        value = json.loads(self.path.read_text(encoding="utf-8"))
        value["username"] = "Bob"
        self.path.write_text(json.dumps(value), encoding="utf-8")
        self.assertEqual(self.store.load().username, "Bob")
        self.assertEqual(self.store.load().password, "")

    def test_uncheck_and_encryption_failure_never_leave_plaintext(self):
        """取消记忆移除密文；DPAPI失败只记账号，不用明文或固定密钥降级。"""
        with patch("app.preferences.login_store.protect", side_effect=OSError("blocked")):
            warning = self.store.save("Alice", "do-not-leak-me", True)
        self.assertTrue(warning)
        self.assertNotIn("do-not-leak-me", self.path.read_text(encoding="utf-8"))
        self.store.forget_password()
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")),
                         {"version": 1, "username": "Alice"})

    def test_corruption_is_nonfatal(self):
        """首次运行、错误JSON、无效密文都不影响打开登录窗口。"""
        self.assertEqual(self.store.load().username, "")
        self.path.write_text("broken-json", encoding="utf-8")
        self.assertEqual(self.store.load().password, "")
        self.path.write_text(json.dumps({"version": 1, "username": "Alice",
                                         "secret": "not base64!"}), encoding="utf-8")
        self.assertEqual(self.store.load().username, "Alice")
        self.assertEqual(self.store.load().password, "")

    def test_versions_and_cloud_servers_have_separate_paths(self):
        """Local/Cloud及本地测试/公网环境不能共享密码密文。"""
        folder = Path(self.directory.name)
        local = login_preferences("local", folder)
        cloud = login_preferences("cloud", folder, "https://server.example")
        test = login_preferences("cloud", folder, "http://127.0.0.1:8080")
        self.assertEqual(len({local.path, cloud.path, test.path}), 3)
        self.assertEqual(login_preferences("cloud", folder, "https://server.example/").path,
                         cloud.path)


if __name__ == "__main__":
    unittest.main()

