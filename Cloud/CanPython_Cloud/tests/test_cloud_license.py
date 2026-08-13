"""云端版上位机的机器密钥和离线许可证测试。"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.cloud_auth.machine_keys import MachineKeyStore
from app.cloud_auth.license_service import CloudLicenseService
from app.cloud_auth.crypto import issue_encrypted_license
from app.cloud_auth.offline_password import hash_offline_password


def utc_now():
    return datetime.now(timezone.utc)


class CloudLicenseTests(unittest.TestCase):
    def test_machine_private_key_is_persistent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = MachineKeyStore(Path(folder))
            first = store.private_key_bytes()
            second = MachineKeyStore(Path(folder)).private_key_bytes()
            self.assertEqual(first, second)

    def test_installed_license_allows_offline_login(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            signing = Ed25519PrivateKey.generate()
            keys = MachineKeyStore(Path(folder))
            service = CloudLicenseService(
                data_dir=Path(folder), signing_public_key=signing.public_key()
            )
            payload = {
                "format": "STM32_CAN_CLOUD_LICENSE_V1",
                "license_id": "test-license",
                "user_id": "user-1",
                "username": "tester",
                "display_name": "测试员",
                "role": "USER",
                "permissions": ["flash.execute"],
                "machine_id": keys.machine_id,
                "not_before": utc_now().isoformat(),
                "expires_at": (utc_now() + timedelta(days=1)).isoformat(),
                "license_version": 1,
                "issued_at": utc_now().isoformat(),
                "offline_password_hash": hash_offline_password("offline-secret"),
            }
            blob = issue_encrypted_license(payload, keys.public_key(), signing)
            service.install(blob)
            session = service.offline_login("tester", "offline-secret")
            self.assertEqual(session.username, "tester")
            self.assertEqual(session.role, "USER")

            with self.assertRaisesRegex(ValueError, "账号和密码"):
                service.offline_login("tester", "wrong")


if __name__ == "__main__":
    unittest.main()
