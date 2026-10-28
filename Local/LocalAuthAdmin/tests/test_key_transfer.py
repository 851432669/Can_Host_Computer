"""一次性恢复钥迁移回归；临时密钥只在内存，不读用户剪贴板或原私钥。"""
import copy
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Local/CanPython_Local"))
from admin_tool import key_transfer as protocol
from admin_tool.auto_keys import target_name
from admin_tool.migration_windows import unprotect_original
from app.preferences.windows_secret import protect
import migrate_recovery_key as migration


def raw(key):
    return key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())


class KeyTransferTests(unittest.TestCase):
    def setUp(self):
        self.original = X25519PrivateKey.generate()
        self.public = self.original.public_key()
        self.receiver, self.challenge = protocol.new_receiver(self.public, now=100)

    def response(self):
        return protocol.encrypt_existing(raw(self.original), self.challenge, self.public,
            protocol.verification_code(self.challenge), now=101)

    def test_real_crypto_roundtrip_requires_original_key_and_receiver(self):
        response = self.response()
        self.assertEqual(protocol.decrypt_response(self.receiver, self.challenge, response, self.public, now=102), raw(self.original))
        self.assertNotIn(protocol.encode(raw(self.original)), json.dumps(response))
        with self.assertRaises(ValueError):
            protocol.decrypt_response(X25519PrivateKey.generate(), self.challenge, response, self.public, now=102)
        self.assertEqual(migration.credential_target(self.public), target_name("recovery", self.public))

    def test_clipboard_substitution_or_wrong_code_cannot_release_key(self):
        with self.assertRaisesRegex(ValueError, "校验码"):
            protocol.encrypt_existing(raw(self.original), self.challenge, self.public, "wrong", now=101)
        altered = copy.deepcopy(self.challenge)
        altered["receiver_public"] = protocol.encode(protocol.public_raw(X25519PrivateKey.generate().public_key()))
        with self.assertRaisesRegex(ValueError, "校验码"):
            protocol.encrypt_existing(raw(self.original), altered, self.public,
                protocol.verification_code(self.challenge), now=101)
        with self.assertRaisesRegex(ValueError, "不匹配"):
            protocol.encrypt_existing(raw(X25519PrivateKey.generate()), self.challenge, self.public,
                protocol.verification_code(self.challenge), now=101)

    def test_modified_response_wrong_session_and_expiration_are_rejected(self):
        for field, value in (("id", "other"), ("nonce", protocol.encode(b"x" * 12)),
                             ("ciphertext", protocol.encode(b"x" * 48))):
            response = self.response()
            response[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                protocol.decrypt_response(self.receiver, self.challenge, response, self.public, now=102)
        with self.assertRaisesRegex(ValueError, "失效"):
            protocol.decrypt_response(self.receiver, self.challenge, self.response(), self.public, now=401)

    def test_receiver_installs_directly_and_clears_only_its_own_response(self):
        """实际协议结合模拟剪贴板与保管库，绝不输出明文私钥或创建文件。"""
        clipboard = {"text": ""}
        def write(text):
            clipboard["text"] = text
        def read():
            value = json.loads(clipboard["text"])
            if value.get("format") == protocol.REQUEST:
                clipboard["text"] = json.dumps(protocol.encrypt_existing(raw(self.original), value,
                    self.public, protocol.verification_code(value)))
            return clipboard["text"]
        with patch.object(migration, "write_clipboard", side_effect=write), \
                patch.object(migration, "read_clipboard", side_effect=read), \
                patch.object(migration, "store_secret", return_value=True) as stored, patch("builtins.print"):
            migration.receive(self.public, 300)
        stored.assert_called_once_with(target_name("recovery", self.public), raw(self.original))
        self.assertEqual(clipboard["text"], "")

    def test_sender_never_reads_key_before_receiver_code_confirmation(self):
        with patch.object(migration, "read_clipboard", return_value=json.dumps(self.challenge)), \
                patch.object(migration, "validate_challenge"), patch("builtins.input", return_value="WRONG"), \
                patch.object(migration, "find_original", side_effect=AssertionError("不能读取私钥")):
            with self.assertRaisesRegex(ValueError, "未读取原私钥"):
                migration.send(self.public, Path("unused"))

    @unittest.skipUnless(sys.platform == "win32", "DPAPI需要Windows")
    def test_original_windows_dpapi_decoder_uses_memory_only(self):
        encrypted = protect(raw(self.original), b"CAN-AUDIT-ADMIN-PRIVATE-V1")
        fake_path = SimpleNamespace(is_file=lambda: True, stat=lambda: SimpleNamespace(st_size=len(encrypted)),
                                    read_bytes=lambda: encrypted)
        with patch("admin_tool.migration_windows.Path", return_value=fake_path):
            self.assertEqual(unprotect_original("not-a-real-file"), raw(self.original))
