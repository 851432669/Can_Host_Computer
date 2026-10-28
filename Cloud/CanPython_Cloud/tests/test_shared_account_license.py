"""账号级云端许可证跨机导入、密码验证与已知撤销状态回归。"""
import base64
from contextlib import closing
from datetime import datetime, timedelta, timezone
import tempfile
from pathlib import Path
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.cloud_auth.account_license import FORMAT, issue_account_license, canonical
from app.cloud_auth.license_service import CloudLicenseService
from app.cloud_auth.offline_password import hash_offline_password


class SharedCloudLicenseTests(unittest.TestCase):
    def setUp(self):
        """两份临时机器密钥和状态索引，签名密钥只存在内存。"""
        self.temp = tempfile.TemporaryDirectory()
        self.key = Ed25519PrivateKey.generate()
        self.services = [CloudLicenseService(Path(self.temp.name) / f"pc-{i}", self.key.public_key()) for i in (1, 2)]
        now = datetime.now(timezone.utc)
        self.payload = {"format": FORMAT, "authorization_scope": "ACCOUNT", "license_id": "shared-1",
            "user_id": "user-shared", "username": "shared", "role": "USER", "permissions": ["flash.execute"],
            "not_before": (now-timedelta(minutes=1)).isoformat(), "expires_at": (now+timedelta(days=30)).isoformat(),
            "issued_at": now.isoformat(), "authorization_generation": 1, "license_version": 1,
            "offline_password_hash": hash_offline_password("test-password")}

    def tearDown(self):
        """仅清理本用例目录，生产许可证与密钥不会被读取。"""
        for service in self.services:
            service.close()
        self.temp.cleanup()

    def blob(self):
        """真实Ed25519签名保留完整账号授权和状态快照。"""
        return issue_account_license(self.payload, self.key)

    def test_two_computers_use_same_file_and_password(self):
        """全新电脑不需要原电脑密钥或预先在线激活。"""
        blob = self.blob()
        self.assertNotEqual(self.services[0].keys.machine_id, self.services[1].keys.machine_id)
        for service in self.services:
            service.install(blob)
            session = service.offline_login("shared", "test-password")
            self.assertEqual(session.machine_id, service.keys.machine_id)
            with self.assertRaises(ValueError):
                service.offline_login("shared", "wrong-password")
            with self.assertRaises(ValueError):
                service.offline_login("other-account", "test-password", service.store.license_path_for("shared"))

    def test_known_revocation_cannot_be_overwritten_by_old_shared_file(self):
        """收到更高代数中止后，重导入旧文件也不能恢复权限。"""
        blob = self.blob()
        service = self.services[0]
        installed = service.install(blob)
        state = {"format": "STM32_CAN_AUTH_STATE_V1", "authorization_scope": "ACCOUNT", "machine_id": "",
            "username": "shared", "user_id": "user-shared", "authorization_generation": 2,
            "status": "REVOKED", "license_id": None, "issued_at": datetime.now(timezone.utc).isoformat()}
        service.apply_authorization_state({"payload": state,
            "signature": base64.b64encode(self.key.sign(canonical(state))).decode()})
        with self.assertRaises(ValueError):
            service.install(blob)
        self.assertEqual(installed.read_bytes(), blob)
        with self.assertRaises(ValueError):
            service.offline_login("shared", "test-password")

    def test_tampered_signature_and_expired_grant_rejected_before_install(self):
        """坏签名/已到期文件不得写入账号许可证。"""
        blob = bytearray(self.blob())
        blob[-8] ^= 1
        with self.assertRaises(ValueError):
            self.services[0].install(bytes(blob))
        self.payload["expires_at"] = (datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):
            self.services[0].install(self.blob())

    def test_state_cache_tampering_is_not_accepted(self):
        """离线最新状态仍重验服务器签名，不能通过编辑SQLite提升角色。"""
        service = self.services[0]
        service.install(self.blob())
        import sqlite3
        with closing(sqlite3.connect(service.authorization_states.path)) as db:
            db.execute("UPDATE authorization_states SET generation=999")
            db.commit()
        with self.assertRaisesRegex(ValueError, "状态校验失败"):
            service.authorization_states.require_current(self.payload, service.keys.machine_id)
