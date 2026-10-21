"""跨机恢复密码测试：随机测试私钥，不读取真实管理员私钥或用户历史。"""
import base64
import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch
from fixtures import AuditFixture
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from app.storage.audit_recovery import wrap_key, unwrap_key, read_envelope, ensure_recovery, public_key_id
from app.storage.trace_reader import page_frames
from viewer.repository import AuditReader
from viewer.admin_keys import provision, load_private_key, save_backup

class AdminRecoveryTests(AuditFixture, unittest.TestCase):
    """模拟其他Windows用户无法使用原DPAPI，验证仅持匹配私钥可读取完整数据。"""

    def test_foreign_machine_database_and_frames(self):
        """恢复文件和私钥同时正确才可跨机解锁；原DB与帧文件保持加密。"""
        private = X25519PrivateKey.generate()
        envelope = wrap_key(self.scope.key, self.scope.owner_id, private.public_key())
        path = self.scope.directory / "key.admin.json"
        path.write_text(json.dumps(envelope), encoding="utf-8")
        with patch("viewer.repository.unprotect", side_effect=OSError("foreign Windows")):
            with self.assertRaisesRegex(ValueError, "原Windows"):
                AuditReader(self.store.path)
            reader = AuditReader(self.store.path, private)
            try:
                self.assertIn("跨机", reader.unlock_mode)
                self.assertEqual(reader.rows("upgrade_records")["total"], 1)
                self.assertEqual(len(page_frames(reader, self.task_id, 3)["rows"]), 50)
                self.assertEqual(reader.scope.key, self.scope.key)
            finally:
                reader.close()

    def test_wrong_private_owner_and_tampering(self):
        """另一管理员私钥、其他账号目录、篡改密文均不可恢复密钥。"""
        private = X25519PrivateKey.generate()
        envelope = wrap_key(self.scope.key, self.scope.owner_id, private.public_key())
        with self.assertRaises(ValueError):
            unwrap_key(envelope, self.scope.owner_id, X25519PrivateKey.generate())
        with self.assertRaises(ValueError):
            unwrap_key(envelope, "0"*64, private)
        changed = dict(envelope)
        raw = bytearray(base64.b64decode(changed["ciphertext"]))
        raw[-1] ^= 1
        changed["ciphertext"] = base64.b64encode(raw).decode()
        with self.assertRaisesRegex(ValueError, "损坏"):
            unwrap_key(changed, self.scope.owner_id, private)
        self.assertNotIn(self.scope.key.hex(), json.dumps(envelope))

    def test_copied_account_folder_without_original_dpapi(self):
        """真正复制加密DB与帧文件到另一目录，移除原DPAPI仍可由管理员恢复读取。"""
        private = X25519PrivateKey.generate()
        path = self.scope.directory / "key.admin.json"
        path.write_text(json.dumps(wrap_key(self.scope.key, self.scope.owner_id,
                                            private.public_key())), encoding="utf-8")
        self.store.close()  # 用户退出后再复制，不能只复制未checkpoint的WAL主库。
        target = Path(self.temp.name) / "foreign-computer" / self.scope.owner_id
        shutil.copytree(self.scope.directory, target)
        (target / "key.dpapi").unlink()
        reader = AuditReader(target / "audit.db", private)
        try:
            self.assertIn("跨机", reader.unlock_mode)
            self.assertEqual(reader.rows("upgrade_records")["total"], 1)
            self.assertEqual(page_frames(reader, self.task_id)["total"], 450)
        finally:
            reader.close()

    def test_old_encrypted_library_requires_origin_preparation(self):
        """缺少恢复文件不能绕过原DPAPI；必须原电脑补建，不修改原库。"""
        (self.scope.directory / "key.admin.json").unlink(missing_ok=True)
        private = X25519PrivateKey.generate()
        with patch("viewer.repository.unprotect", side_effect=OSError("foreign Windows")):
            with self.assertRaisesRegex(ValueError, "原电脑"):
                AuditReader(self.store.path, private)
        ensure_recovery(self.scope.directory, self.scope.key, self.scope.owner_id, private.public_key())
        with patch("viewer.repository.unprotect", side_effect=OSError("foreign Windows")):
            reader = AuditReader(self.store.path, private)
            reader.close()

    def test_existing_envelope_is_preserved_and_key_rotation_not_silent(self):
        """同一封装不重写，不自动覆盖另一把管理员密钥体系的历史恢复文件。"""
        path = self.scope.directory / "key.admin.json"
        before = path.read_bytes()
        ensure_recovery(self.scope.directory, self.scope.key, self.scope.owner_id)
        self.assertEqual(before, path.read_bytes())
        with self.assertRaisesRegex(ValueError, "变更"):
            ensure_recovery(self.scope.directory, self.scope.key, self.scope.owner_id,
                            X25519PrivateKey.generate().public_key())
        self.assertEqual(before, path.read_bytes())

    def test_admin_dpapi_key_and_encrypted_portable_backup(self):
        """管理员本机私钥受DPAPI保护，跨机配发使用密码加密PEM且拒绝覆盖。"""
        path = Path(self.temp.name) / "test-admin.dpapi"
        public = provision(path)
        key = load_private_key(path)
        self.assertEqual(public, provision(path))
        backup = Path(self.temp.name) / "admin.admin-key.pem"
        save_backup(key, backup, b"test-backup-password")
        with self.assertRaises(TypeError):
            load_private_key(backup)
        with self.assertRaises(ValueError):
            load_private_key(backup, b"wrong-password")
        restored = load_private_key(backup, b"test-backup-password")
        self.assertEqual(public_key_id(restored.public_key()), public_key_id(key.public_key()))
        with self.assertRaises(FileExistsError):
            save_backup(key, backup, b"other-password")

if __name__ == "__main__":
    unittest.main()
