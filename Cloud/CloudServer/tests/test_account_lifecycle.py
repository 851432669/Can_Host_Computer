"""账号搜索、中止与逻辑注销生命周期测试。"""

import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401，确保测试库加载全部外键表
from app.db.base import Base
from app.db.models.license import RegistrationApplication
from app.db.models.organization import Organization
from app.db.models.user import User
from app.repositories.users import UserRepository
from app.services.account_admin import AccountAdminService
from app.services.errors import BusinessError


class AccountLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(Organization(id=1, name="Default"))
        self.super_admin = User(
            id=1, organization_id=1, public_id="super", username="admin",
            username_normalized="admin", display_name="超级管理员",
            password_hash="hash", role="SUPER_ADMIN", status="ACTIVE",
        )
        self.web_admin = User(
            id=2, organization_id=1, public_id="web", username="manager",
            username_normalized="manager", display_name="网页管理员",
            password_hash="hash", role="WEB_ADMIN", status="ACTIVE",
        )
        self.active = self._device_user(3, "Alpha_User", "ACTIVE")
        self.disabled = self._device_user(4, "Beta_User", "DISABLED")
        self.deleted = self._device_user(5, "Old_User", "DELETED")
        self.rejected = self._device_user(6, "Rejected_User", "REJECTED")
        self.pending = self._device_user(7, "Pending_User", "PENDING_REVIEW")
        self.deleted.deleted_at = datetime.now(timezone.utc)
        self.deleted.deleted_by_user_id = 1
        self.db.add_all([
            self.super_admin, self.web_admin, self.active,
            self.disabled, self.deleted, self.rejected, self.pending,
        ])
        for index, user in enumerate(
            (self.active, self.disabled, self.deleted, self.rejected, self.pending), 1
        ):
            self.db.add(RegistrationApplication(
                id=index, public_id=f"registration-{index}", user_id=user.id,
                machine_id=f"machine-{index}", machine_name="PC",
                machine_public_key_pem="key", claim_token_digest="digest",
            ))
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def _device_user(identifier: int, username: str, status: str) -> User:
        return User(
            id=identifier, organization_id=1, public_id=f"user-{identifier}",
            username=username, username_normalized=username.casefold(),
            display_name=username, password_hash="hash", role="USER", status=status,
        )

    def test_search_filters_username_and_hides_deleted_by_default(self) -> None:
        repository = UserRepository(self.db)
        items, total = repository.search_registered(
            username="alpha", status=None, include_deleted=False,
            offset=0, limit=20,
        )
        self.assertEqual(total, 1)
        self.assertEqual([item.username for item in items], ["Alpha_User"])

        deleted, deleted_total = repository.search_registered(
            username=None, status="DELETED", include_deleted=True,
            offset=0, limit=20,
        )
        self.assertEqual(deleted_total, 1)
        self.assertEqual(deleted[0].username, "Old_User")

    def test_pending_and_rejected_applications_are_not_accounts(self) -> None:
        """申请数据继续保留，但账号管理列表只展示可管理的正式账号。"""
        items, total = UserRepository(self.db).search_registered(
            username=None, status=None, include_deleted=False,
            offset=0, limit=20,
        )
        self.assertEqual(total, 2)
        self.assertEqual(
            {item.username for item in items}, {"Alpha_User", "Beta_User"}
        )

    def test_only_super_admin_can_soft_delete(self) -> None:
        service = AccountAdminService(self.db)
        # SQLite不会把BigInteger主键视为自增；本测试聚焦生命周期状态，
        # 审计落库由MySQL端到端验收覆盖。
        service.audit.add = lambda **_kwargs: None
        with self.assertRaises(BusinessError) as context:
            service.soft_delete(self.active.public_id, self.web_admin)
        self.assertEqual(context.exception.status_code, 403)

        result = service.soft_delete(self.active.public_id, self.super_admin)
        self.assertEqual(result.status, "DELETED")
        self.assertIsNotNone(result.deleted_at)
        self.assertEqual(result.deleted_by_user_id, self.super_admin.id)

    def test_deleted_username_remains_reserved(self) -> None:
        result = UserRepository(self.db).by_normalized_username("old_user")
        self.assertEqual(result.status, "DELETED")

    def test_revoke_advances_only_target_account_generation(self) -> None:
        """全局中止账号A不能改变账号B的授权代数或状态。"""
        service = AccountAdminService(self.db)
        service.audit.add = lambda **_kwargs: None
        before_other = self.disabled.authorization_generation
        service.revoke_authorization(self.active.public_id, self.super_admin)
        self.assertEqual(self.active.status, "DISABLED")
        self.assertEqual(self.active.authorization_generation, 1)
        self.assertEqual(self.disabled.authorization_generation, before_other)


if __name__ == "__main__":
    unittest.main()
