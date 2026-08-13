"""注册领取凭证不得以明文进入数据库。"""

import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef0123456789")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")

from app.services.registration_tokens import create_claim_token, verify_claim_token


class RegistrationTokenTests(unittest.TestCase):
    def test_claim_token_store_value_is_not_raw_token(self) -> None:
        raw, stored = create_claim_token()
        self.assertNotEqual(raw, stored)
        self.assertTrue(verify_claim_token(raw, stored))

    def test_wrong_claim_token_is_rejected(self) -> None:
        _raw, stored = create_claim_token()
        self.assertFalse(verify_claim_token("wrong-token", stored))


if __name__ == "__main__":
    unittest.main()
