"""云端忘记密码申请的数据校验测试。"""

import unittest

from pydantic import ValidationError

from app.schemas.password_reset import PasswordResetApply, PasswordResetComplete


class PasswordResetSchemaTests(unittest.TestCase):
    def test_apply_requires_username_and_bound_machine(self) -> None:
        value = PasswordResetApply(username="operator", machine_id="PC-12345678")
        self.assertEqual(value.username, "operator")

    def test_complete_rejects_empty_password(self) -> None:
        with self.assertRaises(ValidationError):
            PasswordResetComplete(
                claim_token="x" * 32, machine_id="PC-12345678", new_password=""
            )


if __name__ == "__main__":
    unittest.main()
