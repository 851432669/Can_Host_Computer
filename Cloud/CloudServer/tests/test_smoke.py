"""不依赖外部服务的基础回归测试。"""

import os
import unittest

from pydantic import ValidationError

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef0123456789")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")

from app.core.security import hash_password, normalize_username, verify_password
from app.main import app
from app.schemas.flash_records import FlashRecordCreate
from app.services.signing_payload import canonical_payload, payload_sha256


class SmokeTests(unittest.TestCase):
    def test_routes_are_registered(self) -> None:
        paths = set(app.openapi()["paths"])
        self.assertIn("/api/v1/auth/login", paths)
        self.assertIn("/api/v1/auth/heartbeat", paths)
        self.assertIn("/api/v1/auth/logout", paths)
        self.assertIn("/api/v1/flash-records", paths)
        self.assertIn("/api/v1/admin/users", paths)
        self.assertIn("/api/v1/registration/apply", paths)
        self.assertIn("/api/v1/admin/registrations", paths)
        self.assertIn("/api/v1/password-reset/apply", paths)
        self.assertIn("/api/v1/admin/password-resets", paths)
        self.assertNotIn("/api/v1/admin/authorizations", paths)

    def test_password_hash_uses_random_salt(self) -> None:
        first = hash_password("中文密码")
        second = hash_password("中文密码")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("中文密码", first))
        self.assertFalse(verify_password("错误密码", first))

    def test_username_normalization_is_case_insensitive(self) -> None:
        self.assertEqual(normalize_username(" Admin "), "admin")

    def test_failed_record_duration_must_be_minus_one(self) -> None:
        with self.assertRaises(ValidationError):
            FlashRecordCreate(
                event_id="00000000-0000-0000-0000-000000000001",
                device_uid="00112233445566778899AABB",
                can_adapter="PCAN-USB",
                can_channel="PCAN_USBBUS1",
                can_bitrate=125000,
                firmware_file_name="CAN_App_B.bin",
                firmware_file_format="BIN",
                firmware_file_size=1024,
                firmware_sha256="0" * 64,
                status="FAILED",
                duration_seconds=2.5,
                started_at="2026-08-11T00:00:00Z",
            )

    def test_signing_payload_is_deterministic(self) -> None:
        first = {"username": "operator", "role": "OPERATOR", "version": 1}
        second = {"version": 1, "role": "OPERATOR", "username": "operator"}
        self.assertEqual(canonical_payload(first), canonical_payload(second))
        self.assertEqual(payload_sha256(first), payload_sha256(second))


if __name__ == "__main__":
    unittest.main()
