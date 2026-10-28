"""真实SQLCipher：密码派生信息加密、丢库恢复、旧库只读迁移和错误密钥拒绝。"""
import base64
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import shutil
import unittest
from contextlib import closing
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from issuance_store import IssuanceStore
from admin_tool.issuance_schema import create_schema, record_values
from app.auth.crypto import AUTHORIZATION_FORMAT, REQUEST_FORMAT, canonical_json
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from admin_tool.issuance_crypto import load_store_key
try:
    from .store_fixture import EncryptedStoreFixture
    from .test_issuance_store import registration_document
except ImportError:
    from store_fixture import EncryptedStoreFixture
    from test_issuance_store import registration_document


class EncryptedIssuanceTests(EncryptedStoreFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "managed/issued_authorizations.db"

    def seed(self):
        store = IssuanceStore(self.path)
        doc = registration_document("SensitiveOperator", "SHARED")
        doc["payload"]["request"]["password"]["hash"] = "DERIVED_PASSWORD_INFORMATION_" * 3
        store.record_issuance(doc)
        self.assertEqual(store.backup_warning, "")
        store.close()
        return doc

    def test_database_and_backups_hide_password_material_and_sqlite_cannot_read(self):
        doc = self.seed()
        files = list(self.path.parent.rglob("*.db"))
        self.assertGreaterEqual(len(files), 2)
        for path in files:
            data = path.read_bytes()
            self.assertFalse(data.startswith(b"SQLite format 3"))
            self.assertNotIn(b"SensitiveOperator", data)
            self.assertNotIn(b"DERIVED_PASSWORD_INFORMATION", data)
            with closing(sqlite3.connect(path)) as plain:
                with self.assertRaises(sqlite3.DatabaseError):
                    plain.execute("SELECT * FROM issued_authorizations").fetchall()
        store = IssuanceStore(self.path)
        try:
            self.assertEqual(store.latest_authorization("SensitiveOperator"), doc)
        finally:
            store.close()

    def test_wrong_key_never_overwrites_or_falls_back_to_plaintext(self):
        self.seed()
        digest = hashlib.sha256(self.path.read_bytes()).digest()
        with self.assertRaises(ValueError):
            IssuanceStore(self.path, key=b"W" * 32)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), digest)

    def test_missing_database_restores_encrypted_backup_with_original_records(self):
        self.seed()
        self.path.unlink()
        store = IssuanceStore(self.path)
        try:
            self.assertIn("恢复", store.storage_status)
            with self.assertRaisesRegex(ValueError, "已经注册"):
                store.ensure_registration_available("SensitiveOperator")
        finally:
            store.close()

    def test_missing_database_and_backups_does_not_create_empty_library(self):
        self.seed()
        self.path.unlink()
        for path in (self.path.parent / "backups").glob("*.db"):
            self.assertTrue(path.resolve().is_relative_to(self.root.resolve()))
            path.unlink()
        with self.assertRaisesRegex(ValueError, "禁止静默创建空库"):
            IssuanceStore(self.path)
        self.assertFalse(self.path.exists())

    def legacy(self, *, tampered=False):
        private = Ed25519PrivateKey.generate()
        document = registration_document("LegacyOperator", "OLD-PC")
        document["format"] = AUTHORIZATION_FORMAT
        document["payload"]["request"]["format"] = REQUEST_FORMAT
        document["signature"] = base64.b64encode(private.sign(canonical_json(document["payload"]))).decode()
        if tampered:
            document["payload"]["role"] = "ADMIN"
        legacy = self.root / "legacy.db"
        with closing(sqlite3.connect(legacy)) as db:
            create_schema(db)
            db.execute("INSERT INTO issued_authorizations VALUES(" + ",".join("?" * 19) + ")", record_values(document))
            db.commit()
        return legacy, private

    def test_verified_legacy_history_migrates_without_modifying_original(self):
        legacy, private = self.legacy()
        original = legacy.read_bytes()
        with patch("app.auth.crypto.load_public_key", return_value=private.public_key()):
            store = IssuanceStore(self.path, old_paths=[legacy])
        try:
            self.assertIn("迁移1条", store.storage_status)
            with self.assertRaisesRegex(ValueError, "已经注册"):
                store.ensure_registration_available("LegacyOperator")
            self.assertEqual(legacy.read_bytes(), original)
            self.assertFalse(self.path.read_bytes().startswith(b"SQLite format 3"))
        finally:
            store.close()

    def test_invalid_legacy_signature_leaves_source_and_target_untouched(self):
        legacy, private = self.legacy(tampered=True)
        original = legacy.read_bytes()
        with patch("app.auth.crypto.load_public_key", return_value=private.public_key()), self.assertRaises(ValueError):
            IssuanceStore(self.path, old_paths=[legacy])
        self.assertEqual(legacy.read_bytes(), original)
        self.assertFalse(self.path.exists())

    def test_backup_failure_does_not_report_committed_issuance_as_rolled_back(self):
        store = IssuanceStore(self.path)
        doc = registration_document("BackupFailure", "SHARED")
        try:
            with patch("issuance_store.backup_database", side_effect=OSError("full disk")):
                store.record_issuance(doc)
            self.assertIn("备份失败", store.backup_warning)
            self.assertIsNotNone(store.registered_account("BackupFailure"))
        finally:
            store.close()

    def test_store_key_uses_protected_recovery_credential_and_stable_separate_domain(self):
        first, second = X25519PrivateKey.generate(), X25519PrivateKey.generate()
        with patch("admin_tool.issuance_crypto.load_recovery_key", return_value=first):
            key = load_store_key()
            self.assertEqual(len(key), 32)
            self.assertEqual(key, load_store_key())
        with patch("admin_tool.issuance_crypto.load_recovery_key", return_value=second):
            self.assertNotEqual(key, load_store_key())

    def test_missing_credential_does_not_create_database(self):
        with patch("admin_tool.issuance_database.load_store_key", side_effect=ValueError("管理员凭据未配置")):
            with self.assertRaisesRegex(ValueError, "凭据未配置"):
                IssuanceStore(self.path)
        self.assertFalse(self.path.exists())

    def test_different_legacy_libraries_are_not_silently_merged(self):
        legacy, private = self.legacy()
        other = self.root / "other.db"
        shutil.copy2(legacy, other)
        doc = registration_document("AnotherOperator", "OLD-PC")
        doc["format"] = AUTHORIZATION_FORMAT
        doc["payload"]["request"]["format"] = REQUEST_FORMAT
        doc["signature"] = base64.b64encode(private.sign(canonical_json(doc["payload"]))).decode()
        with closing(sqlite3.connect(other)) as db:
            db.execute("INSERT INTO issued_authorizations VALUES(" + ",".join("?" * 19) + ")", record_values(doc))
            db.commit()
        with patch("app.auth.crypto.load_public_key", return_value=private.public_key()), self.assertRaisesRegex(ValueError, "多份不同"):
            IssuanceStore(self.path, old_paths=[legacy, other])
        self.assertFalse(self.path.exists())

    def test_oversized_legacy_document_is_rejected_before_json_parsing(self):
        legacy, _ = self.legacy()
        with closing(sqlite3.connect(legacy)) as db:
            db.execute("UPDATE issued_authorizations SET authorization_json=?", ("x" * 1048577,))
            db.commit()
        with self.assertRaisesRegex(ValueError, "大小上限"):
            IssuanceStore(self.path, old_paths=[legacy])
        self.assertFalse(self.path.exists())
