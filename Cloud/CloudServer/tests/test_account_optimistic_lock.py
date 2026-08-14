"""账号授权乐观锁：旧页面不得覆盖其他管理员刚保存的数据。"""

import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401，加载全部ORM元数据
from app.db.base import Base
from app.db.models.license import RegistrationApplication
from app.db.models.organization import Organization
from app.db.models.user import User
from app.repositories.users import UserRepository
from app.schemas.account_admin import AccountAuthorizationUpdate
from app.services.account_admin import AccountAdminService
from app.services.errors import BusinessError


class AccountOptimisticLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(Organization(id=1, name="Default"))
        self.admin = User(
            id=1, organization_id=1, public_id="admin", username="admin",
            username_normalized="admin", display_name="管理员",
            password_hash="hash", role="WEB_ADMIN", status="ACTIVE",
        )
        self.user = User(
            id=2, organization_id=1, public_id="device-user", username="operator",
            username_normalized="operator", display_name="操作员",
            password_hash="hash", role="USER", status="ACTIVE",
        )
        self.db.add_all([self.admin, self.user])
        self.db.add(RegistrationApplication(
            id=1, public_id="registration", user_id=2,
            machine_id="machine", machine_name="PC",
            machine_public_key_pem="key", claim_token_digest="digest",
        ))
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_conditional_update_accepts_current_revision_and_rejects_stale_revision(self) -> None:
        start = datetime(2026, 8, 14, tzinfo=timezone.utc)
        repository = UserRepository(self.db)
        first = repository.update_authorization_if_revision(
            user_id=self.user.id, expected_revision=0, role="USER", status="ACTIVE",
            starts_at=start, expires_at=start + timedelta(days=7),
        )
        self.db.commit()
        second = repository.update_authorization_if_revision(
            user_id=self.user.id, expected_revision=0, role="DEVICE_ADMIN", status="ACTIVE",
            starts_at=start, expires_at=start + timedelta(days=30),
        )
        self.db.commit()
        self.db.refresh(self.user)

        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(self.user.authorization_revision, 1)
        self.assertEqual(self.user.role, "USER")
        # SQLite测试库返回无时区datetime；生产MySQL/API仍按UTC约定处理。
        self.assertEqual(
            self.user.authorization_expires_at.replace(tzinfo=timezone.utc),
            start + timedelta(days=7),
        )

    def test_service_returns_409_when_revision_is_stale(self) -> None:
        start = datetime(2026, 8, 14, tzinfo=timezone.utc)
        payload = AccountAuthorizationUpdate(
            role="USER", expected_revision=5,
            authorization_starts_at=start,
            authorization_expires_at=start + timedelta(days=7),
        )
        service = AccountAdminService(self.db)
        service.audit.add = lambda **_kwargs: None
        with self.assertRaises(BusinessError) as context:
            service.update_authorization(self.user.public_id, payload, self.admin)
        self.assertEqual(context.exception.status_code, 409)
        self.assertEqual(context.exception.code, "ACCOUNT_VERSION_CONFLICT")

    def test_revoke_invalidates_an_open_edit_page(self) -> None:
        service = AccountAdminService(self.db)
        service.audit.add = lambda **_kwargs: None
        service.revoke_authorization(self.user.public_id, self.admin)

        start = datetime(2026, 8, 14, tzinfo=timezone.utc)
        updated = UserRepository(self.db).update_authorization_if_revision(
            user_id=self.user.id, expected_revision=0, role="USER", status="ACTIVE",
            starts_at=start, expires_at=start + timedelta(days=7),
        )
        self.assertFalse(updated)


if __name__ == "__main__":
    unittest.main()
