"""合并工具自动密钥交互：确认后加载签发凭据，日志自动加载且不选择文件。"""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from PyQt6.QtWidgets import QApplication, QPushButton
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from fixtures import AuditFixture
from admin_tool.window import AdminWindow
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from app.gui.popovers import PopoverMessageBox as Message
from viewer.key_controls import AdminKeyBar


class AutomaticAdminTests(AuditFixture, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_signer_uses_only_vault_key_after_explicit_confirmation(self):
        """真实签名文件可导入；取消不加载私钥，文件框只负责申请/授权文件。"""
        root = Path(self.temp.name)
        client = LocalAuthorizationService(LocalAuthStore(root / "auth.db"))
        request, output = root / "account.canreq.json", root / "account.canauth.json"
        key = Ed25519PrivateKey.generate()
        client.create_request("REGISTER", "automatic", request, password="test-password")
        with patch.dict(os.environ, {"CAN_AUTH_ADMIN_DATA_DIR": self.temp.name}):
            signer = AdminWindow()
        try:
            self.assertFalse(hasattr(signer, "private_key"))
            self.assertFalse(hasattr(signer, "choose_key"))
            with patch("admin_tool.window.QFileDialog.getOpenFileName", return_value=(str(request), "")):
                signer.choose_request()
            self.assertTrue(signer.sign_button.isEnabled())
            with patch.object(Message, "question", return_value=Message.StandardButton.No), \
                    patch("admin_tool.window.load_signing_key", side_effect=AssertionError("取消不得读密钥")):
                signer.sign_request()
            self.assertFalse(output.exists())
            with patch.object(Message, "question", return_value=Message.StandardButton.Yes), \
                    patch("admin_tool.window.load_signing_key", return_value=key) as loaded, \
                    patch("admin_tool.window.QFileDialog.getSaveFileName", return_value=(str(output), "")), \
                    patch.object(Message, "information"):
                signer.sign_request()
            loaded.assert_called_once_with()
            self.assertTrue(output.is_file())
            with patch("app.auth.crypto.load_public_key", return_value=key.public_key()):
                self.assertEqual(client.import_authorization(output), ("IMPORT_ACCOUNT", None))
                client.login("automatic", "test-password")
        finally:
            signer.close()
            client.close()

    def test_log_recovery_autoload_has_no_private_file_selection(self):
        """恢复条仅有刷新凭据，内存密钥自动交给只读日志加载层。"""
        key = X25519PrivateKey.generate()
        with patch("viewer.key_controls.load_recovery_key", return_value=key) as loaded:
            bar = AdminKeyBar()
        try:
            loaded.assert_called_once_with()
            self.assertIs(bar.private_key, key)
            self.assertEqual([b.text() for b in bar.findChildren(QPushButton)], ["刷新管理员凭据"])
            with patch("viewer.key_controls.load_recovery_key", side_effect=ValueError("凭据缺失")):
                bar.refresh()
            self.assertIsNone(bar.private_key)
            self.assertIn("凭据缺失", bar.status.text())
        finally:
            bar.close()
