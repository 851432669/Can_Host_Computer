"""网页调整现有账号角色和授权期限，并生成新版离线许可证。"""

from sqlalchemy import select

from app.core.time import ensure_utc, utc_now
from app.db.models.license import OfflineLicense, RegistrationApplication
from app.db.models.password_reset import PasswordResetApplication
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.schemas.account_admin import AccountAuthorizationUpdate
from app.services.errors import BusinessError
from app.services.license_issuer import LicenseIssuer


class AccountAdminService:
    def __init__(self, db):
        self.db = db
        self.users = UserRepository(db)
        self.audit = AuditRepository(db)

    def update_authorization(self, public_id: str, payload: AccountAuthorizationUpdate, admin: User):
        user = self.users.by_public_id(public_id)
        if not user:
            raise BusinessError("账号不存在", code="USER_NOT_FOUND", status_code=404)
        application = self.db.scalar(
            select(RegistrationApplication).where(RegistrationApplication.user_id == user.id)
        )
        if not application:
            raise BusinessError("该账号没有云端机器注册信息", code="MACHINE_NOT_REGISTERED", status_code=409)
        starts_at = ensure_utc(payload.authorization_starts_at)
        expires_at = ensure_utc(payload.authorization_expires_at)
        user.role = "ADMIN" if payload.role == "ADMIN" else "OPERATOR"
        user.authorization_starts_at = starts_at
        user.authorization_expires_at = expires_at
        user.status = "ACTIVE"
        license_record = LicenseIssuer(self.db).issue(
            user, application, payload.role, starts_at, expires_at
        )
        self.audit.add(
            action="ACCOUNT_AUTHORIZATION_UPDATED",
            actor_user_id=admin.id,
            object_type="USER",
            object_id=user.public_id,
            detail={"role": payload.role, "license_id": license_record.public_id},
        )
        self.db.commit()
        return user

    def revoke_authorization(self, public_id: str, admin: User):
        """立即禁止在线登录，并撤销服务器记录中的全部有效机器许可证。"""
        user = self.users.by_public_id(public_id)
        if not user:
            raise BusinessError("账号不存在", code="USER_NOT_FOUND", status_code=404)
        application = self.db.scalar(
            select(RegistrationApplication).where(
                RegistrationApplication.user_id == user.id
            )
        )
        if not application:
            raise BusinessError(
                "该账号不是上位机注册账号", code="MACHINE_NOT_REGISTERED",
                status_code=409,
            )
        now = utc_now()
        licenses = self.db.scalars(
            select(OfflineLicense).where(
                OfflineLicense.user_id == user.id,
                OfflineLicense.status == "ACTIVE",
            )
        )
        for license_record in licenses:
            license_record.status = "REVOKED"
            license_record.revoked_at = now
        user.status = "DISABLED"
        for reset in self.db.scalars(
            select(PasswordResetApplication).where(
                PasswordResetApplication.user_id == user.id,
                PasswordResetApplication.status.in_(["PENDING_REVIEW", "APPROVED"]),
            )
        ):
            reset.status = "CANCELLED"
            reset.rejection_reason = "账号授权已被管理员中止"
        self.audit.add(
            action="ACCOUNT_AUTHORIZATION_REVOKED",
            actor_user_id=admin.id,
            object_type="USER", object_id=user.public_id,
            detail={"revoked_at": now.isoformat()},
        )
        self.db.commit()
        return user
