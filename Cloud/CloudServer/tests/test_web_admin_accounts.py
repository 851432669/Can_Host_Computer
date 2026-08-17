"""网页管理员授权、并发保存、中止和逻辑注销测试。"""

import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.models.organization import Organization
from app.db.models.user import User
from app.schemas.web_admin_accounts import WebAdminAccountUpdate
from app.services.errors import BusinessError
from app.services.web_admin_accounts import WebAdminAccountService


class WebAdminAccountTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(Organization(id=1, name="Default"))
        self.super = User(
            id=1, organization_id=1, public_id="super", username="admin",
            username_normalized="admin", display_name="超级管理员",
            password_hash="hash", role="SUPER_ADMIN", status="ACTIVE",
        )
        self.web = User(
            id=2, organization_id=1, public_id="web", username="webadmin",
            username_normalized="webadmin", display_name="网页管理员",
            password_hash="hash", role="WEB_ADMIN", status="DISABLED",
        )
        self.db.add_all([self.super, self.web]); self.db.commit()

    def tearDown(self) -> None:
        self.db.close(); self.engine.dispose()

    def test_save_reactivates_and_stale_revision_is_rejected(self) -> None:
        start = datetime.now(timezone.utc)
        payload = WebAdminAccountUpdate(
            expected_revision=0, authorization_starts_at=start,
            authorization_expires_at=start + timedelta(days=7),
        )
        service = WebAdminAccountService(self.db)
        updated = service.save("web", payload, self.super)
        self.assertEqual(updated.status, "ACTIVE")
        with self.assertRaises(BusinessError) as context:
            service.save("web", payload, self.super)
        self.assertEqual(context.exception.code, "ACCOUNT_VERSION_CONFLICT")

    def test_disabled_web_admin_can_be_logically_deleted(self) -> None:
        deleted = WebAdminAccountService(self.db).soft_delete("web", self.super)
        self.assertEqual(deleted.status, "DELETED")
        self.assertIsNotNone(deleted.deleted_at)

