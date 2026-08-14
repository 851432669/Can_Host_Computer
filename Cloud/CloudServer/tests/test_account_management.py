"""网页账号管理的授权时长和输入规则测试。"""

import unittest
from datetime import datetime, timedelta, timezone

from app.schemas.account_admin import AccountAuthorizationUpdate
from app.schemas.users import UserView


class AccountManagementTests(unittest.TestCase):
    def test_duration_days_is_derived_from_start_and_end(self) -> None:
        start = datetime(2026, 8, 12, tzinfo=timezone.utc)
        view = UserView(
            public_id="user-1", username="tester", display_name="测试员",
            role="OPERATOR", status="ACTIVE",
            authorization_starts_at=start,
            authorization_expires_at=start + timedelta(days=30),
            last_login_at=None, created_at=start,
        )
        self.assertEqual(view.authorization_duration_days, 30)

    def test_update_accepts_role_and_date_range(self) -> None:
        start = datetime(2026, 8, 12, tzinfo=timezone.utc)
        payload = AccountAuthorizationUpdate(
            role="USER", expected_revision=0, authorization_starts_at=start,
            authorization_expires_at=start + timedelta(days=90),
        )
        self.assertEqual(payload.role, "USER")
        self.assertEqual(payload.expected_revision, 0)


if __name__ == "__main__":
    unittest.main()
