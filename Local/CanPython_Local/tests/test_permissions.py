"""普通用户与管理员功能权限回归测试。"""

from __future__ import annotations

import unittest

from app.auth.permissions import permissions_for_role


class RolePermissionsTest(unittest.TestCase):
    def test_only_admin_can_switch_app(self) -> None:
        """只有明确的ADMIN角色可以切换A/B App槽位。"""
        self.assertTrue(permissions_for_role("ADMIN").can_switch_app)
        self.assertTrue(permissions_for_role("admin").can_switch_app)
        self.assertFalse(permissions_for_role("USER").can_switch_app)
        self.assertFalse(permissions_for_role("").can_switch_app)
        self.assertFalse(permissions_for_role("UNKNOWN").can_switch_app)


if __name__ == "__main__":
    unittest.main()
