"""服务器许可证的加密、签名和机器绑定测试。"""

import unittest
from datetime import timedelta

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from app.core.time import utc_now
from app.services.license_crypto import (
    LicenseValidationError,
    decrypt_license,
    issue_encrypted_license,
)


class LicenseCryptoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.signing_key = Ed25519PrivateKey.generate()
        self.machine_key = X25519PrivateKey.generate()
        self.payload = {
            "format": "STM32_CAN_CLOUD_LICENSE_V1",
            "license_id": "license-001",
            "username": "operator",
            "role": "USER",
            "machine_id": "PC-001",
            "not_before": utc_now().isoformat(),
            "expires_at": (utc_now() + timedelta(days=30)).isoformat(),
            "license_version": 1,
        }

    def test_owner_machine_can_decrypt_and_verify(self) -> None:
        blob = issue_encrypted_license(
            self.payload, self.machine_key.public_key(), self.signing_key
        )
        decoded = decrypt_license(
            blob,
            self.machine_key,
            self.signing_key.public_key(),
            expected_machine_id="PC-001",
        )
        self.assertEqual(decoded["license_id"], "license-001")

    def test_other_machine_cannot_decrypt(self) -> None:
        blob = issue_encrypted_license(
            self.payload, self.machine_key.public_key(), self.signing_key
        )
        with self.assertRaises(LicenseValidationError):
            decrypt_license(
                blob,
                X25519PrivateKey.generate(),
                self.signing_key.public_key(),
                expected_machine_id="PC-001",
            )

    def test_tampered_ciphertext_is_rejected(self) -> None:
        blob = bytearray(
            issue_encrypted_license(
                self.payload, self.machine_key.public_key(), self.signing_key
            )
        )
        blob[-1] ^= 0x01
        with self.assertRaises(LicenseValidationError):
            decrypt_license(
                bytes(blob), self.machine_key, self.signing_key.public_key(),
                expected_machine_id="PC-001",
            )

    def test_expired_license_is_rejected(self) -> None:
        self.payload["expires_at"] = (utc_now() - timedelta(seconds=1)).isoformat()
        blob = issue_encrypted_license(
            self.payload, self.machine_key.public_key(), self.signing_key
        )
        with self.assertRaisesRegex(LicenseValidationError, "过期"):
            decrypt_license(
                blob, self.machine_key, self.signing_key.public_key(),
                expected_machine_id="PC-001",
            )


if __name__ == "__main__":
    unittest.main()
