"""许可证中的离线密码验证值必须独立、可验证且不含明文。"""

import unittest

from app.services.offline_password import hash_offline_password, verify_offline_password


class OfflinePasswordTests(unittest.TestCase):
    def test_correct_password_matches_but_plaintext_is_not_stored(self) -> None:
        encoded = hash_offline_password("secret-123")
        self.assertNotIn("secret-123", encoded)
        self.assertTrue(verify_offline_password("secret-123", encoded))
        self.assertFalse(verify_offline_password("wrong", encoded))


if __name__ == "__main__":
    unittest.main()
