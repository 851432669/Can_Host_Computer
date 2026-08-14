"""四级角色和逻辑注销规则测试。"""

import unittest

from app.db.models.user import User
from app.services.roles import (
    account_can_login,
    is_super_admin,
    is_web_admin,
    license_role,
)


class RolesAndSoftDeleteTests(unittest.TestCase):
    def test_web_permissions_are_separate_from_device_permissions(self) -> None:
        self.assertFalse(is_web_admin("USER"))
        self.assertFalse(is_web_admin("DEVICE_ADMIN"))
        self.assertTrue(is_web_admin("WEB_ADMIN"))
        self.assertTrue(is_web_admin("SUPER_ADMIN"))
        self.assertFalse(is_super_admin("WEB_ADMIN"))
        self.assertTrue(is_super_admin("SUPER_ADMIN"))

    def test_only_device_roles_can_be_written_into_machine_license(self) -> None:
        self.assertEqual(license_role("USER"), "USER")
        self.assertEqual(license_role("DEVICE_ADMIN"), "ADMIN")
        with self.assertRaises(ValueError):
            license_role("WEB_ADMIN")

    def test_deleted_account_can_never_login(self) -> None:
        self.assertTrue(account_can_login("ACTIVE", deleted_at=None))
        self.assertFalse(account_can_login("DISABLED", deleted_at=None))
        self.assertFalse(account_can_login("DELETED", deleted_at=object()))

    def test_user_model_keeps_soft_delete_audit_fields(self) -> None:
        self.assertIn("deleted_at", User.__table__.columns)
        self.assertIn("deleted_by_user_id", User.__table__.columns)


if __name__ == "__main__":
    unittest.main()
