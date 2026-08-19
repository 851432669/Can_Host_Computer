"""绑定电脑发起、网页审批、一次性完成的密码重置业务。"""

import base64

from sqlalchemy import select

from app.core.security import hash_password, normalize_username
from app.core.time import utc_now
from app.db.models.license import RegistrationApplication
from app.db.models.password_reset import PasswordResetApplication
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.repositories.password_resets import PasswordResetRepository
from app.repositories.users import UserRepository
from app.schemas.password_reset import PasswordResetAccepted, PasswordResetStatus
from app.services.errors import BusinessError
from app.services.registration_tokens import create_claim_token, verify_claim_token
from app.services.license_issuer import LicenseIssuer
from app.services.roles import license_role
from app.services.authorization_state import signed_authorization_state


class PasswordResetService:
    """集中实现 PasswordReset 相关业务规则与流程。"""
    def __init__(self, db):
        """初始化 PasswordResetService，保存依赖并建立默认状态。"""
        self.db = db
        self.users = UserRepository(db)
        self.resets = PasswordResetRepository(db)

    def apply(self, payload):
        """创建或保存apply相关数据或处理结果。"""
        user = self.users.by_normalized_username(normalize_username(payload.username))
        application = None if not user else self.db.scalar(select(RegistrationApplication).where(
            RegistrationApplication.user_id == user.id,
            RegistrationApplication.machine_id == payload.machine_id,
        ))
        if not user or not application:
            raise BusinessError("账号或绑定电脑不匹配", code="RESET_IDENTITY_MISMATCH", status_code=403)
        if self.resets.pending_for_user(user.id):
            raise BusinessError("已有未完成的密码重置申请", code="RESET_ALREADY_PENDING", status_code=409)
        raw_token, digest = create_claim_token()
        item = self.resets.add(PasswordResetApplication(
            user_id=user.id, machine_id=payload.machine_id,
            claim_token_digest=digest,
        ))
        self.db.commit()
        return PasswordResetAccepted(
            application_id=item.public_id, claim_token=raw_token, status=item.status
        )

    def _authenticate(self, public_id, payload):
        """执行authenticate内部辅助逻辑。"""
        item = self.resets.by_public_id(public_id)
        if (not item or item.machine_id != payload.machine_id or
                not verify_claim_token(payload.claim_token, item.claim_token_digest)):
            raise BusinessError("密码重置凭证无效", code="INVALID_RESET_CLAIM", status_code=403)
        return item

    def status(self, public_id, payload):
        """处理status对应的业务流程。"""
        item = self._authenticate(public_id, payload)
        return PasswordResetStatus(
            application_id=item.public_id, status=item.status,
            rejection_reason=item.rejection_reason,
        )

    def complete(self, public_id, payload):
        """更新complete相关数据或处理结果。"""
        item = self._authenticate(public_id, payload)
        if item.status != "APPROVED":
            raise BusinessError("密码重置尚未批准", code="RESET_NOT_APPROVED", status_code=409)
        user = self.db.get(User, item.user_id)
        user.password_hash = hash_password(payload.new_password)
        item.status = "COMPLETED"
        item.completed_at = utc_now()
        # 修改密码后撤销所有已有登录会话，避免旧刷新令牌继续使用。
        for session in self.db.scalars(select(LoginSession).where(
            LoginSession.user_id == user.id,
            LoginSession.revoked_at.is_(None),
        )):
            session.revoked_at = item.completed_at
        application = self.db.scalar(select(RegistrationApplication).where(
            RegistrationApplication.user_id == user.id,
            RegistrationApplication.machine_id == item.machine_id,
        ))
        license_record = None
        if (
            application and user.authorization_starts_at
            and user.authorization_expires_at and user.status == "ACTIVE"
        ):
            license_record = LicenseIssuer(self.db).issue(
                user, application,
                license_role(user.role),
                user.authorization_starts_at, user.authorization_expires_at,
                offline_password=payload.new_password,
            )
        self.db.commit()
        result = self.status(public_id, payload)
        if license_record:
            result.license_base64 = base64.b64encode(
                license_record.encrypted_blob
            ).decode("ascii")
            result.license_expires_at = license_record.expires_at
            result.authorization_state = signed_authorization_state(
                user, item.machine_id, license_record
            )
        return result


class PasswordResetAdminService:
    """集中实现 PasswordResetAdmin 相关业务规则与流程。"""
    def __init__(self, db):
        """初始化 PasswordResetAdminService，保存依赖并建立默认状态。"""
        self.db = db
        self.resets = PasswordResetRepository(db)

    def decide(self, public_id, payload, admin):
        """保存管理员对当前申请的批准或拒绝决定。"""
        item = self.resets.by_public_id(public_id)
        if not item:
            raise BusinessError("密码重置申请不存在", code="RESET_NOT_FOUND", status_code=404)
        if item.status != "PENDING_REVIEW":
            raise BusinessError("当前状态不允许重复审核", code="INVALID_RESET_STATE", status_code=409)
        item.reviewed_by = admin.id
        item.reviewed_at = utc_now()
        item.status = "APPROVED" if payload.decision == "APPROVE" else "REJECTED"
        item.rejection_reason = payload.rejection_reason
        self.db.commit()
        return item
