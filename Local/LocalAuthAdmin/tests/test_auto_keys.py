"""管理员自动凭据边界；测试不读取真实管理员密钥，也不生成私钥文件。"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Local/CanPython_Local"))
from admin_tool import auto_keys, credential_vault


def raw(key):
    return key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())


class AutoKeyTests(unittest.TestCase):
    def test_each_purpose_loads_only_matching_key_from_vault(self):
        """签发和日志恢复分别绑定内置公钥，不接受错误用途的凭据。"""
        for purpose, kind in (("signing", Ed25519PrivateKey), ("recovery", X25519PrivateKey)):
            key = kind.generate()
            with patch.object(auto_keys, "expected_public", return_value=key.public_key()), \
                    patch.object(auto_keys, "read_secret", return_value=raw(key)) as read:
                loaded = auto_keys.load_key(purpose)
                self.assertEqual(raw(loaded), raw(key))
                read.assert_called_once_with(auto_keys.target_name(purpose, key.public_key()))
            with patch.object(auto_keys, "expected_public", return_value=key.public_key()), \
                    patch.object(auto_keys, "read_secret", return_value=raw(kind.generate())):
                with self.assertRaisesRegex(ValueError, "不匹配"):
                    auto_keys.load_key(purpose)

    def test_missing_and_malformed_credentials_do_not_create_replacement(self):
        key = Ed25519PrivateKey.generate()
        for value in (None, b"bad"):
            with patch.object(auto_keys, "expected_public", return_value=key.public_key()), \
                    patch.object(auto_keys, "read_secret", return_value=value), \
                    patch.object(auto_keys, "store_secret", side_effect=AssertionError("不能初始化")):
                with self.assertRaises(ValueError):
                    auto_keys.load_signing_key()

    def test_install_validates_type_and_pair_before_writing(self):
        key = Ed25519PrivateKey.generate()
        with patch.object(auto_keys, "expected_public", return_value=key.public_key()), \
                patch.object(auto_keys, "store_secret", return_value=True) as store:
            for wrong in (Ed25519PrivateKey.generate(), X25519PrivateKey.generate()):
                with self.assertRaisesRegex(ValueError, "不匹配"):
                    auto_keys.install_existing_key("signing", wrong)
            store.assert_not_called()
            self.assertTrue(auto_keys.install_existing_key("signing", key))
            store.assert_called_once_with(auto_keys.target_name("signing", key.public_key()), raw(key))

    def test_existing_different_credential_is_never_overwritten(self):
        with patch.object(credential_vault, "read_secret", return_value=b"original"), \
                patch.object(credential_vault, "api", side_effect=AssertionError("不能写入")):
            self.assertFalse(credential_vault.store_secret("unused-test", b"original"))
            with self.assertRaisesRegex(ValueError, "未覆盖"):
                credential_vault.store_secret("unused-test", b"different")

    @unittest.skipUnless(sys.platform == "win32", "需要Windows凭据保管库")
    def test_real_windows_vault_roundtrip_uses_unique_temporary_target(self):
        """实际CredWrite/CredRead/CredDelete；从不触碰正式凭据目标。"""
        import secrets
        import uuid
        target = "CanHostComputer/Test/" + uuid.uuid4().hex
        value = secrets.token_bytes(32)
        try:
            self.assertIsNone(credential_vault.read_secret(target))
            self.assertTrue(credential_vault.store_secret(target, value))
            self.assertEqual(credential_vault.read_secret(target), value)
            self.assertFalse(credential_vault.store_secret(target, value))
            with self.assertRaises(ValueError):
                credential_vault.store_secret(target, secrets.token_bytes(32))
        finally:
            credential_vault.remove_test_secret(target)
        self.assertIsNone(credential_vault.read_secret(target))
