"""网页审批注册申请并由服务器自动签发机器绑定许可证。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utc_now
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.registrations import RegistrationRepository
from app.schemas.registration_admin import RegistrationDecision
from app.services.errors import BusinessError
from app.services.license_issuer import LicenseIssuer
from app.services.roles import DEVICE_ADMIN, USER


class RegistrationAdminService:
    """集中实现 RegistrationAdmin 相关业务规则与流程。"""
    def __init__(self, db: Session):
        """初始化 RegistrationAdminService，保存依赖并建立默认状态。"""
        self.db = db
        self.registrations = RegistrationRepository(db)
        self.audit = AuditRepository(db)

    def decide(self, public_id: str, decision: RegistrationDecision, admin: User):
        """保存管理员对当前申请的批准或拒绝决定。"""
        application = self.registrations.by_public_id(public_id)
        if not application:
            raise BusinessError("注册申请不存在", code="APPLICATION_NOT_FOUND", status_code=404)
        if application.status != "PENDING_REVIEW":
            raise BusinessError("当前状态不允许重复审批", code="INVALID_APPLICATION_STATE", status_code=409)
        user = self.db.get(User, application.user_id)
        now = utc_now()
        application.reviewed_by = admin.id
        application.reviewed_at = now

        if decision.decision == "REJECT":
            application.status = "REJECTED"
            application.rejection_reason = decision.rejection_reason
            user.status = "REJECTED"
            self.audit.add(
                action="REGISTRATION_REJECTED",
                actor_user_id=admin.id,
                object_type="REGISTRATION_APPLICATION",
                object_id=application.public_id,
                detail={"reason": decision.rejection_reason},
            )
            self.db.commit()
            return application

        starts_at = ensure_utc(decision.authorization_starts_at)
        expires_at = ensure_utc(decision.authorization_expires_at)
        role = decision.role
        user.role = DEVICE_ADMIN if role == "ADMIN" else USER
        # 初次审批只表示许可证已经就绪。用户必须先在登录页领取许可证，
        # 领取成功后才转为 ACTIVE，确保“先下载许可证、后在线登录”的流程不可绕过。
        user.status = "PENDING_LICENSE_CLAIM"
        user.authorization_starts_at = starts_at
        user.authorization_expires_at = expires_at
        license_record = LicenseIssuer(self.db).issue(
            user, application, role, starts_at, expires_at
        )
        application.status = "APPROVED"
        self.audit.add(
            action="REGISTRATION_APPROVED_AND_LICENSE_ISSUED",
            actor_user_id=admin.id,
            object_type="OFFLINE_LICENSE",
            object_id=license_record.public_id,
            detail={
                "application_id": application.public_id,
                "role": role,
                "expires_at": expires_at.isoformat(),
            },
        )
        self.db.commit()
        return application
