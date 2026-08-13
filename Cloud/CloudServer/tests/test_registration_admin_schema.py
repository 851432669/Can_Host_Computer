"""管理员审批与调整授权日期的输入规则。"""

import unittest
from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from app.schemas.registration_admin import RegistrationDecision


class RegistrationDecisionTests(unittest.TestCase):
    def test_approval_requires_role_and_valid_date_range(self) -> None:
        now = datetime.now(timezone.utc)
        with self.assertRaises(ValidationError):
            RegistrationDecision(
                decision="APPROVE",
                role="USER",
                authorization_starts_at=now,
                authorization_expires_at=now - timedelta(days=1),
            )

    def test_rejection_requires_reason(self) -> None:
        with self.assertRaises(ValidationError):
            RegistrationDecision(decision="REJECT")


if __name__ == "__main__":
    unittest.main()
