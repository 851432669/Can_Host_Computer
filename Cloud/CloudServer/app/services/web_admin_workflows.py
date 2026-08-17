"""网页管理员注册、超级管理员审批和原浏览器密码重置。"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password, normalize_username
from app.core.time import utc_now
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.db.models.web_admin_application import (
    WebAdminPasswordResetApplication, WebAdminRegistrationApplication,
)
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.repositories.web_admin_applications import WebAdminApplicationRepository
from app.schemas.web_admin_workflows import (
    WebAdminWorkflowAccepted, WebAdminWorkflowStatus,
)
from app.services.errors import BusinessError
from app.services.registration_tokens import create_claim_token, verify_claim_token
from app.services.roles import SUPER_ADMIN, WEB_ADMIN, is_super_admin


class WebAdminWorkflowService:
    """集中实现 WebAdminWorkflow 相关业务规则与流程。"""
    def __init__(self, db):
        """初始化 WebAdminWorkflowService，保存依赖并建立默认状态。"""
        self.db = db
        self.users = UserRepository(db)
        self.applications = WebAdminApplicationRepository(db)
        self.audit = AuditRepository(db)

    def apply_registration(self, payload):
        """提交注册资料并保存待审核申请信息。"""
        normalized = normalize_username(payload.username)
        existing_user = self.users.by_normalized_username(normalized)
        if existing_user:
            if existing_user.role == WEB_ADMIN and existing_user.status == "REJECTED":
                return self._reapply_rejected_registration(existing_user, payload)
            raise BusinessError("账号已存在或正在审核", code="USERNAME_EXISTS", status_code=409)
        organization_id = self.db.scalar(select(User.organization_id).where(
            User.role == SUPER_ADMIN
        ))
        if organization_id is None:
            raise BusinessError("系统尚未初始化超级管理员", code="SYSTEM_NOT_READY", status_code=503)
        raw_token, digest = create_claim_token()
        user = User(
            organization_id=organization_id, username=payload.username.strip(),
            username_normalized=normalized, display_name=payload.display_name.strip(),
            password_hash=hash_password(payload.password), role=WEB_ADMIN,
            status="PENDING_REVIEW",
        )
        try:
            self.db.add(user)
            self.db.flush()
            application = WebAdminRegistrationApplication(
                user_id=user.id, claim_token_digest=digest,
            )
            self.db.add(application)
            self.db.flush()
            self.audit.add(
                action="WEB_ADMIN_REGISTRATION_APPLIED", actor_user_id=user.id,
                object_type="WEB_ADMIN_REGISTRATION", object_id=application.public_id,
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise BusinessError("账号已存在或正在审核", code="USERNAME_EXISTS", status_code=409) from exc
        return WebAdminWorkflowAccepted(
            application_id=application.public_id, claim_token=raw_token,
            status=application.status,
        )

    def _reapply_rejected_registration(self, user, payload):
        """允许被拒绝的网页管理员账号修改资料后重新提交超级管理员审核。"""
        application = self.applications.registration_for_user(user.id)
        if not application or application.status != "REJECTED":
            raise BusinessError(
                "账号状态异常，无法重新申请", code="INVALID_REAPPLY_STATE",
                status_code=409,
            )
        raw_token, digest = create_claim_token()
        user.display_name = payload.display_name.strip()
        user.password_hash = hash_password(payload.password)
        user.status = "PENDING_REVIEW"
        application.claim_token_digest = digest
        application.status = "PENDING_REVIEW"
        application.requested_at = utc_now()
        application.reviewed_by = None
        application.reviewed_at = None
        application.rejection_reason = None
        self.audit.add(
            action="WEB_ADMIN_REGISTRATION_REAPPLIED",
            actor_user_id=user.id,
            object_type="WEB_ADMIN_REGISTRATION",
            object_id=application.public_id,
        )
        self.db.commit()
        return WebAdminWorkflowAccepted(
            application_id=application.public_id,
            claim_token=raw_token,
            status=application.status,
        )

    @staticmethod
    def _require_super(actor):
        """校验require super相关数据或处理结果。"""
        if not is_super_admin(actor.role):
            raise BusinessError("需要超级管理员权限", code="SUPER_ADMIN_REQUIRED", status_code=403)

    @staticmethod
    def _verify_claim(application, claim_token: str):
        """校验verify claim相关数据或处理结果。"""
        if not application or not verify_claim_token(
            claim_token, application.claim_token_digest
        ):
            raise BusinessError("申请凭证无效", code="INVALID_CLAIM", status_code=403)

    def registration_status(self, public_id, payload):
        """查询注册申请的最新审核状态。"""
        application = self.applications.registration(public_id)
        self._verify_claim(application, payload.claim_token)
        return WebAdminWorkflowStatus(
            application_id=application.public_id, status=application.status,
            rejection_reason=application.rejection_reason,
        )

    def decide_registration(self, public_id, decision, actor):
        """更新decide registration相关数据或处理结果。"""
        self._require_super(actor)
        application = self.applications.registration(public_id)
        if not application:
            raise BusinessError("申请不存在", code="APPLICATION_NOT_FOUND", status_code=404)
        if application.status != "PENDING_REVIEW":
            raise BusinessError("当前状态不能重复审核", code="INVALID_APPLICATION_STATE", status_code=409)
        user = self.db.get(User, application.user_id)
        application.reviewed_by = actor.id
        application.reviewed_at = utc_now()
        application.status = "APPROVED" if decision.decision == "APPROVE" else "REJECTED"
        application.rejection_reason = decision.rejection_reason
        user.status = "ACTIVE" if decision.decision == "APPROVE" else "REJECTED"
        if decision.decision == "APPROVE":
            # 新网页管理员默认授权7天，后续由超级管理员在网页账号管理中调整。
            user.authorization_starts_at = application.reviewed_at
            user.authorization_expires_at = application.reviewed_at + timedelta(days=7)
        self.audit.add(
            action=f"WEB_ADMIN_REGISTRATION_{application.status}",
            actor_user_id=actor.id, object_type="WEB_ADMIN_REGISTRATION",
            object_id=application.public_id,
        )
        self.db.commit()
        return application

    def apply_password_reset(self, payload):
        """提交密码重置申请并等待管理员审核。"""
        user = self.users.by_normalized_username(normalize_username(payload.username))
        if not user or user.role != WEB_ADMIN or user.status == "DELETED":
            raise BusinessError("网页管理员账号不存在", code="WEB_ADMIN_NOT_FOUND", status_code=404)
        if self.applications.pending_password_reset_for_user(user.id):
            raise BusinessError("已有未完成的密码重置申请", code="RESET_ALREADY_PENDING", status_code=409)
        raw_token, digest = create_claim_token()
        application = WebAdminPasswordResetApplication(
            user_id=user.id, claim_token_digest=digest,
        )
        self.db.add(application)
        self.db.flush()
        self.audit.add(
            action="WEB_ADMIN_PASSWORD_RESET_APPLIED", actor_user_id=user.id,
            object_type="WEB_ADMIN_PASSWORD_RESET", object_id=application.public_id,
        )
        self.db.commit()
        return WebAdminWorkflowAccepted(
            application_id=application.public_id, claim_token=raw_token,
            status=application.status,
        )

    def password_reset_status(self, public_id, payload):
        """查询密码重置申请的审核状态。"""
        application = self.applications.password_reset(public_id)
        self._verify_claim(application, payload.claim_token)
        return WebAdminWorkflowStatus(
            application_id=application.public_id, status=application.status,
            rejection_reason=application.rejection_reason,
        )

    def decide_password_reset(self, public_id, decision, actor):
        """更新decide password reset相关数据或处理结果。"""
        self._require_super(actor)
        application = self.applications.password_reset(public_id)
        if not application:
            raise BusinessError("申请不存在", code="APPLICATION_NOT_FOUND", status_code=404)
        if application.status != "PENDING_REVIEW":
            raise BusinessError("当前状态不能重复审核", code="INVALID_APPLICATION_STATE", status_code=409)
        application.reviewed_by = actor.id
        application.reviewed_at = utc_now()
        application.status = "APPROVED" if decision.decision == "APPROVE" else "REJECTED"
        application.rejection_reason = decision.rejection_reason
        self.audit.add(
            action=f"WEB_ADMIN_PASSWORD_RESET_{application.status}",
            actor_user_id=actor.id, object_type="WEB_ADMIN_PASSWORD_RESET",
            object_id=application.public_id,
        )
        self.db.commit()
        return application

    def complete_password_reset(self, public_id, payload):
        """审核通过后提交并保存新密码。"""
        application = self.applications.password_reset(public_id)
        self._verify_claim(application, payload.claim_token)
        if application.status != "APPROVED":
            raise BusinessError("密码重置尚未批准或已经完成", code="RESET_NOT_APPROVED", status_code=409)
        user = self.db.get(User, application.user_id)
        user.password_hash = hash_password(payload.new_password)
        now = utc_now()
        application.status = "COMPLETED"
        application.completed_at = now
        for session in self.db.scalars(select(LoginSession).where(
            LoginSession.user_id == user.id,
            LoginSession.revoked_at.is_(None),
        )):
            session.revoked_at = now
            session.last_seen_at = now
        self.audit.add(
            action="WEB_ADMIN_PASSWORD_RESET_COMPLETED", actor_user_id=user.id,
            object_type="WEB_ADMIN_PASSWORD_RESET", object_id=application.public_id,
        )
        self.db.commit()
        return self.password_reset_status(public_id, payload)
