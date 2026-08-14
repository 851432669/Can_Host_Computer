"""网页管理员注册和原浏览器找回密码流程测试。"""

import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef0123456789")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-admin-password")

from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.core.security import verify_password
from app.db.base import Base
from app.db.models.organization import Organization
from app.db.models.user import User
from app.schemas.web_admin_workflows import (
    WebAdminDecision,
    WebAdminPasswordResetApply,
    WebAdminPasswordResetComplete,
    WebAdminRegistrationApply,
    WebAdminWorkflowClaim,
)
from app.services.errors import BusinessError
from app.services.web_admin_workflows import WebAdminWorkflowService


@compiles(BigInteger, "sqlite")
def _sqlite_big_integer(_type, _compiler, **_kwargs):
    """让SQLite测试库按INTEGER主键执行自增，保持与MySQL行为一致。"""
    return "INTEGER"


class WebAdminWorkflowTests(unittest.TestCase):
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
            id=2, organization_id=1, public_id="web", username="reviewer",
            username_normalized="reviewer", display_name="普通网页管理员",
            password_hash="hash", role="WEB_ADMIN", status="ACTIVE",
        )
        self.db.add_all([self.super_admin, self.web_admin])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _service(self) -> WebAdminWorkflowService:
        service = WebAdminWorkflowService(self.db)
        # SQLite的BigInteger审计主键不自增；审计落库由MySQL验收覆盖。
        service.audit.add = lambda **_kwargs: None
        return service

    def test_only_super_admin_can_approve_web_admin_registration(self) -> None:
        service = self._service()
        accepted = service.apply_registration(WebAdminRegistrationApply(
            username="new_manager", display_name="新管理员", password="secret",
        ))
        with self.assertRaises(BusinessError) as context:
            service.decide_registration(
                accepted.application_id,
                WebAdminDecision(decision="APPROVE"), self.web_admin,
            )
        self.assertEqual(context.exception.status_code, 403)

        service.decide_registration(
            accepted.application_id,
            WebAdminDecision(decision="APPROVE"), self.super_admin,
        )
        status = service.registration_status(
            accepted.application_id,
            WebAdminWorkflowClaim(claim_token=accepted.claim_token),
        )
        self.assertEqual(status.status, "APPROVED")
        user = service.users.by_normalized_username("new_manager")
        self.assertEqual(user.role, "WEB_ADMIN")
        self.assertEqual(user.status, "ACTIVE")

    def test_rejected_web_admin_can_reapply(self) -> None:
        service = self._service()
        first = service.apply_registration(WebAdminRegistrationApply(
            username="retry_manager", display_name="第一次", password="old",
        ))
        service.decide_registration(
            first.application_id,
            WebAdminDecision(decision="REJECT", rejection_reason="资料不完整"),
            self.super_admin,
        )
        second = service.apply_registration(WebAdminRegistrationApply(
            username="retry_manager", display_name="第二次", password="new",
        ))
        self.assertEqual(second.application_id, first.application_id)
        self.assertNotEqual(second.claim_token, first.claim_token)
        self.assertEqual(second.status, "PENDING_REVIEW")
        user = service.users.by_normalized_username("retry_manager")
        self.assertEqual(user.status, "PENDING_REVIEW")
        self.assertEqual(user.display_name, "第二次")

    def test_password_reset_requires_approval_and_claim_token_is_one_time(self) -> None:
        service = self._service()
        accepted = service.apply_password_reset(
            WebAdminPasswordResetApply(username="reviewer")
        )
        with self.assertRaises(BusinessError):
            service.complete_password_reset(
                accepted.application_id,
                WebAdminPasswordResetComplete(
                    claim_token=accepted.claim_token, new_password="new-secret",
                ),
            )
        service.decide_password_reset(
            accepted.application_id,
            WebAdminDecision(decision="APPROVE"), self.super_admin,
        )
        service.complete_password_reset(
            accepted.application_id,
            WebAdminPasswordResetComplete(
                claim_token=accepted.claim_token, new_password="new-secret",
            ),
        )
        self.assertTrue(verify_password("new-secret", self.web_admin.password_hash))
        with self.assertRaises(BusinessError):
            service.complete_password_reset(
                accepted.application_id,
                WebAdminPasswordResetComplete(
                    claim_token=accepted.claim_token, new_password="again",
                ),
            )


if __name__ == "__main__":
    unittest.main()
