"""云端版上位机的机器密钥和离线许可证测试。"""

import tempfile
import unittest
import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.cloud_auth.machine_keys import MachineKeyStore
from app.cloud_auth.license_service import CloudLicenseService
from app.cloud_auth.crypto import issue_encrypted_license
from app.cloud_auth.offline_password import hash_offline_password
from app.cloud_auth.crypto import canonical_json


def utc_now():
    return datetime.now(timezone.utc)


def activate(service, signing, payload) -> None:
    """模拟服务器返回的签名ACTIVE状态，不允许许可证文件自行激活。"""
    state = {
        "format": "STM32_CAN_AUTH_STATE_V1",
        "user_id": payload["user_id"], "username": payload["username"],
        "machine_id": payload["machine_id"],
        "authorization_generation": payload["authorization_generation"],
        "status": "ACTIVE", "license_id": payload["license_id"],
        "issued_at": utc_now().isoformat(),
    }
    service.apply_authorization_state({
        "payload": state,
        "signature": base64.b64encode(
            signing.sign(canonical_json(state))
        ).decode("ascii"),
    })


class CloudLicenseTests(unittest.TestCase):
    def test_revoking_one_account_does_not_affect_another_account(self) -> None:
        """账号A全局中止后，A的历史许可证失效，但账号B仍可离线登录。"""
        with tempfile.TemporaryDirectory() as folder:
            signing = Ed25519PrivateKey.generate()
            keys = MachineKeyStore(Path(folder))
            service = CloudLicenseService(
                data_dir=Path(folder), signing_public_key=signing.public_key()
            )
            payloads = {}
            for username in ("user_a", "user_b"):
                payload = {
                    "format": "STM32_CAN_CLOUD_LICENSE_V1",
                    "license_id": f"license-{username}-1",
                    "user_id": f"id-{username}", "username": username,
                    "display_name": username, "role": "USER",
                    "permissions": ["flash.execute"],
                    "machine_id": keys.machine_id,
                    "not_before": utc_now().isoformat(),
                    "expires_at": (utc_now() + timedelta(days=30)).isoformat(),
                    "license_version": 1, "authorization_generation": 1,
                    "issued_at": utc_now().isoformat(),
                    "offline_password_hash": hash_offline_password("password"),
                }
                payloads[username] = payload
                service.install(issue_encrypted_license(
                    payload, keys.public_key(), signing
                ))
                activate(service, signing, payload)

            revoked = {
                "format": "STM32_CAN_AUTH_STATE_V1",
                "user_id": "id-user_a", "username": "user_a",
                "machine_id": keys.machine_id,
                "authorization_generation": 2,
                "status": "REVOKED", "license_id": None,
                "issued_at": utc_now().isoformat(),
            }
            service.apply_authorization_state({
                "payload": revoked,
                "signature": base64.b64encode(
                    signing.sign(canonical_json(revoked))
                ).decode("ascii"),
            })

            with self.assertRaisesRegex(ValueError, "账号授权已中止"):
                service.offline_login("user_a", "password")
            self.assertEqual(
                service.offline_login("user_b", "password").username, "user_b"
            )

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
                "authorization_generation": 1,
                "issued_at": utc_now().isoformat(),
                "offline_password_hash": hash_offline_password("offline-secret"),
            }
            blob = issue_encrypted_license(payload, keys.public_key(), signing)
            service.install(blob)
            activate(service, signing, payload)
            session = service.offline_login("tester", "offline-secret")
            self.assertEqual(session.username, "tester")
            self.assertEqual(session.role, "USER")

            with self.assertRaisesRegex(ValueError, "账号和密码"):
                service.offline_login("tester", "wrong")

    def test_multiple_accounts_keep_independent_license_files(self) -> None:
        """同一电脑安装多个账号许可证时，不允许后一个覆盖前一个。"""
        with tempfile.TemporaryDirectory() as folder:
            signing = Ed25519PrivateKey.generate()
            keys = MachineKeyStore(Path(folder))
            service = CloudLicenseService(
                data_dir=Path(folder), signing_public_key=signing.public_key()
            )
            for username, password in (("user_a", "password-a"), ("user_b", "password-b")):
                payload = {
                    "format": "STM32_CAN_CLOUD_LICENSE_V1",
                    "license_id": f"license-{username}",
                    "user_id": f"id-{username}",
                    "username": username,
                    "display_name": username,
                    "role": "USER",
                    "permissions": ["flash.execute"],
                    "machine_id": keys.machine_id,
                    "not_before": utc_now().isoformat(),
                    "expires_at": (utc_now() + timedelta(days=1)).isoformat(),
                    "license_version": 1,
                    "authorization_generation": 1,
                    "issued_at": utc_now().isoformat(),
                    "offline_password_hash": hash_offline_password(password),
                }
                service.install(issue_encrypted_license(
                    payload, keys.public_key(), signing
                ))
                activate(service, signing, payload)

            self.assertTrue((Path(folder) / "offline_user_a.canlic").exists())
            self.assertTrue((Path(folder) / "offline_user_b.canlic").exists())
            self.assertEqual(
                service.offline_login("user_a", "password-a").username, "user_a"
            )
            self.assertEqual(
                service.offline_login("user_b", "password-b").username, "user_b"
            )

    def test_license_cannot_be_used_on_another_machine(self) -> None:
        """复制许可证文件不能绕过 X25519 私钥和 machine_id 的机器绑定。"""
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            signing = Ed25519PrivateKey.generate()
            first_keys = MachineKeyStore(Path(first))
            first_service = CloudLicenseService(
                data_dir=Path(first), signing_public_key=signing.public_key()
            )
            payload = {
                "format": "STM32_CAN_CLOUD_LICENSE_V1",
                "license_id": "bound-license",
                "user_id": "bound-user",
                "username": "tester",
                "display_name": "测试员",
                "role": "USER",
                "permissions": ["flash.execute"],
                "machine_id": first_keys.machine_id,
                "not_before": utc_now().isoformat(),
                "expires_at": (utc_now() + timedelta(days=1)).isoformat(),
                "license_version": 1,
                "authorization_generation": 1,
                "issued_at": utc_now().isoformat(),
                "offline_password_hash": hash_offline_password("secret"),
            }
            blob = issue_encrypted_license(payload, first_keys.public_key(), signing)
            first_service.install(blob)
            second_service = CloudLicenseService(
                data_dir=Path(second), signing_public_key=signing.public_key()
            )
            copied = Path(second) / "copied.canlic"
            copied.write_bytes(blob)
            with self.assertRaises(ValueError):
                second_service.offline_login("tester", "secret", copied)


if __name__ == "__main__":
    unittest.main()
