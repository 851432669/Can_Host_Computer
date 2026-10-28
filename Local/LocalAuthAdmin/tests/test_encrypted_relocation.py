"""迁移加密账本到新的程序目录：核验签名、原件不变、错误密钥拒绝。"""
import base64
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from issuance_store import IssuanceStore
from app.auth.crypto import AUTHORIZATION_FORMAT, REQUEST_FORMAT, canonical_json
try:
    from .store_fixture import EncryptedStoreFixture
    from .test_issuance_store import registration_document
except ImportError:
    from store_fixture import EncryptedStoreFixture
    from test_issuance_store import registration_document


class EncryptedRelocationTests(EncryptedStoreFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old = self.root / "previous/issued_authorizations.db"
        self.new = self.root / "chosen-program/issued_authorizations.db"
        self.signer = Ed25519PrivateKey.generate()
        doc = registration_document("RelocationAccount", "ORIGINAL")
        doc["format"] = AUTHORIZATION_FORMAT
        doc["payload"]["request"]["format"] = REQUEST_FORMAT
        doc["signature"] = base64.b64encode(self.signer.sign(canonical_json(doc["payload"]))).decode()
        store = IssuanceStore(self.old)
        store.record_issuance(doc)
        store.close()
        self.digest = hashlib.sha256(self.old.read_bytes()).hexdigest()

    def test_sqlcipher_library_relocates_beside_program_and_preserves_original(self):
        with patch("app.auth.crypto.load_public_key", return_value=self.signer.public_key()):
            store = IssuanceStore(self.new, old_paths=[self.old])
        try:
            self.assertIn("迁移1条", store.storage_status)
            with self.assertRaisesRegex(ValueError, "已经注册"):
                store.ensure_registration_available("RelocationAccount")
            self.assertFalse(self.new.read_bytes().startswith(b"SQLite format 3"))
            self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(), self.digest)
        finally:
            store.close()

    def test_wrong_cipher_key_does_not_replace_or_reinitialize_original_history(self):
        with self.assertRaisesRegex(ValueError, "无法解锁"):
            IssuanceStore(self.new, key=b"X" * 32, old_paths=[self.old])
        self.assertFalse(self.new.exists())
        self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(), self.digest)
