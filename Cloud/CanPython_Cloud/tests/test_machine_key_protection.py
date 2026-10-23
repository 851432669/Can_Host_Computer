"""机器私钥迁移回归；全部使用临时目录和临时密钥，不读取真实用户身份。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from app.cloud_auth import machine_key_storage as storage
from app.cloud_auth.machine_keys import MachineKeyStore


def pem(key):
    """测试构造旧版 PEM，用于比较迁移前后的身份，不写正式密钥。"""
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption())


class MachineKeyProtectionTests(unittest.TestCase):
    def test_new_identity_is_protected_and_persistent(self):
        """新身份直接写密文；重启后私钥和机器 ID 不变。"""
        with tempfile.TemporaryDirectory() as folder:
            keys = MachineKeyStore(Path(folder))
            raw, identity = keys.private_key_bytes(), keys.machine_id
            stored = keys.path.read_bytes()
            self.assertTrue(stored.startswith(storage.MAGIC))
            self.assertNotIn(b"BEGIN PRIVATE KEY", stored)
            self.assertNotIn(raw, stored)
            again = MachineKeyStore(Path(folder))
            self.assertEqual(again.private_key_bytes(), raw)
            self.assertEqual(again.machine_id, identity)
            self.assertEqual(keys.path.read_bytes(), stored)

    def test_legacy_migration_keeps_public_key_and_identity(self):
        """旧 PEM 原地封装，同一私钥/公钥仍能解开旧许可证；不额外留明文备份。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = pem(X25519PrivateKey.generate())
            path = root / "machine_x25519_key.pem"
            path.write_bytes(raw)
            with patch.object(storage, "persist_protected", return_value=raw):
                before = MachineKeyStore(root)
                identity, public = before.machine_id, before.public_key_pem()
            after = MachineKeyStore(root)
            self.assertEqual(after.private_key_bytes(), raw)
            self.assertEqual(after.machine_id, identity)
            self.assertEqual(after.public_key_pem(), public)
            self.assertEqual(list(root.iterdir()), [path])
            self.assertNotEqual(path.read_bytes(), raw)

    def test_corrupted_or_wrong_user_envelope_never_generates_new_key(self):
        """密文损坏/其他 Windows 用户无法解密时保留原文件，拒绝换钥或明文回退。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            keys = MachineKeyStore(root)
            original = keys.path.read_bytes()
            with patch.object(storage, "unprotect", side_effect=OSError("user mismatch")), \
                    patch.object(storage.X25519PrivateKey, "generate") as generate:
                with self.assertRaisesRegex(ValueError, "原 Windows"):
                    MachineKeyStore(root)
                generate.assert_not_called()
            self.assertEqual(keys.path.read_bytes(), original)
            keys.path.write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "格式无效"):
                MachineKeyStore(root)
            self.assertEqual(keys.path.read_bytes(), b"broken")

    def test_pre_migration_license_still_decrypts_after_migration(self):
        """用旧明文身份签发的许可证迁移后仍能解密、验签、校验账号并离线登录。"""
        from datetime import datetime, timedelta, timezone
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from app.cloud_auth.crypto import issue_encrypted_license
        from app.cloud_auth.license_service import CloudLicenseService
        from app.cloud_auth.offline_password import hash_offline_password
        from tests.test_cloud_license import activate
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = pem(X25519PrivateKey.generate())
            (root / "machine_x25519_key.pem").write_bytes(raw)
            with patch.object(storage, "persist_protected", return_value=raw):
                old = MachineKeyStore(root)
                identity, public = old.machine_id, old.public_key()
            now = datetime.now(timezone.utc)
            signing = Ed25519PrivateKey.generate()
            payload = {"format": "STM32_CAN_CLOUD_LICENSE_V1", "license_id": "legacy-license",
                "user_id": "legacy-account", "username": "legacy", "display_name": "旧账号",
                "role": "USER", "permissions": ["flash.execute"], "machine_id": identity,
                "not_before": now.isoformat(), "expires_at": (now+timedelta(days=7)).isoformat(),
                "license_version": 1, "authorization_generation": 1, "issued_at": now.isoformat(),
                "offline_password_hash": hash_offline_password("test-only-password")}
            blob = issue_encrypted_license(payload, public, signing)
            service = CloudLicenseService(root, signing.public_key())
            service.install(blob)
            activate(service, signing, payload)
            self.assertEqual(service.keys.machine_id, identity)
            self.assertEqual(service.offline_login("legacy", "test-only-password").username, "legacy")

    def test_migration_failure_preserves_original_and_cleans_cipher_temp(self):
        """保护或原子替换失败不会丢失旧私钥，也不会留下明文临时文件。"""
        for phase in ("protect", "replace"):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                path = root / "machine_x25519_key.pem"
                raw = pem(X25519PrivateKey.generate())
                path.write_bytes(raw)
                target = "protect" if phase == "protect" else "os.replace"
                with patch("app.cloud_auth.machine_key_storage." + target,
                           side_effect=OSError("simulated disk failure")):
                    with self.assertRaises(OSError):
                        MachineKeyStore(root)
                self.assertEqual(path.read_bytes(), raw)
                self.assertEqual(list(root.iterdir()), [path])

    def test_concurrent_first_start_has_only_one_identity(self):
        """并行启动使用不覆盖的创建，所有进程/线程接受同一原子发布身份。"""
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as executor:
            raw = list(executor.map(lambda _: MachineKeyStore(Path(folder)).private_key_bytes(), range(8)))
            self.assertTrue(all(value == raw[0] for value in raw))
            self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_wrong_type_and_failed_roundtrip_do_not_replace_legacy(self):
        """文件内容必须是 X25519 且保护后可还原；校验失败时停止迁移。"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "machine_x25519_key.pem"
            raw = pem(X25519PrivateKey.generate())
            path.write_bytes(raw)
            with patch.object(storage, "unprotect", return_value=pem(X25519PrivateKey.generate())):
                with self.assertRaisesRegex(ValueError, "保护校验失败"):
                    MachineKeyStore(Path(folder))
            self.assertEqual(path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
