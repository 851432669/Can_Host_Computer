"""网页调整现有账号角色和授权期限，并生成新版离线许可证。"""

from sqlalchemy import select

from app.core.time import ensure_utc, utc_now
from app.db.models.license import OfflineLicense, RegistrationApplication
from app.db.models.password_reset import PasswordResetApplication
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.schemas.account_admin import AccountAuthorizationUpdate
from app.services.errors import BusinessError
from app.services.license_issuer import LicenseIssuer
from app.services.roles import DEVICE_ADMIN, USER
from app.services.roles import is_super_admin


class AccountAdminService:
    """集中实现 AccountAdmin 相关业务规则与流程。"""
    def __init__(self, db):
        """初始化 AccountAdminService，保存依赖并建立默认状态。"""
        self.db = db
        self.users = UserRepository(db)
        self.audit = AuditRepository(db)

    def update_authorization(self, public_id: str, payload: AccountAuthorizationUpdate, admin: User):
        """更新update authorization相关数据或处理结果。"""
        user = self.users.by_public_id(public_id)
        if not user:
            raise BusinessError("账号不存在", code="USER_NOT_FOUND", status_code=404)
        if user.status == "DELETED" or user.deleted_at is not None:
            raise BusinessError("已注销账号不能重新激活", code="USER_DELETED", status_code=409)
        application = self.db.scalar(
            select(RegistrationApplication).where(RegistrationApplication.user_id == user.id)
        )
        if not application:
            raise BusinessError("该账号没有云端机器注册信息", code="MACHINE_NOT_REGISTERED", status_code=409)
        starts_at = ensure_utc(payload.authorization_starts_at)
        expires_at = ensure_utc(payload.authorization_expires_at)
        role = DEVICE_ADMIN if payload.role == "ADMIN" else USER
        updated = self.users.update_authorization_if_revision(
            user_id=user.id,
            expected_revision=payload.expected_revision,
            role=role,
            status="ACTIVE",
            starts_at=starts_at,
            expires_at=expires_at,
        )
        if not updated:
            self.db.rollback()
            raise BusinessError(
                "账号信息已被其他管理员修改，请刷新后重试",
                code="ACCOUNT_VERSION_CONFLICT", status_code=409,
            )
        # 条件UPDATE绕过了当前ORM实例，刷新后再签发许可证和写审计。
        self.db.expire(user)
        self.db.refresh(user)
        license_record = LicenseIssuer(self.db).issue(
            user, application, payload.role, starts_at, expires_at
        )
        self.audit.add(
            action="ACCOUNT_AUTHORIZATION_UPDATED",
            actor_user_id=admin.id,
            object_type="USER",
            object_id=user.public_id,
            detail={
                "role": payload.role,
                "license_id": license_record.public_id,
                "authorization_revision": user.authorization_revision,
            },
        )
        self.db.commit()
        return user

    def revoke_authorization(self, public_id: str, admin: User):
        """立即禁止在线登录，并撤销服务器记录中的全部有效机器许可证。"""
        user = self.users.by_public_id(public_id)
        if not user:
            raise BusinessError("账号不存在", code="USER_NOT_FOUND", status_code=404)
        if user.status == "DELETED" or user.deleted_at is not None:
            raise BusinessError("账号已经注销", code="USER_DELETED", status_code=409)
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
        user.authorization_generation += 1
        # 中止授权会使所有已打开的账号编辑页面失效。
        user.authorization_revision += 1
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
            detail={
                "revoked_at": now.isoformat(),
                "authorization_revision": user.authorization_revision,
            },
        )
        self.db.commit()
        return user

    def soft_delete(self, public_id: str, admin: User):
        """超级管理员逻辑注销账号，永久保留账号名和全部追溯关系。"""
        if not is_super_admin(admin.role):
            raise BusinessError(
                "只有超级管理员可以注销账号",
                code="SUPER_ADMIN_REQUIRED", status_code=403,
            )
        user = self.users.by_public_id(public_id)
        if not user:
            raise BusinessError("账号不存在", code="USER_NOT_FOUND", status_code=404)
        if user.id == admin.id or is_super_admin(user.role):
            raise BusinessError(
                "超级管理员账号不能注销",
                code="SUPER_ADMIN_PROTECTED", status_code=409,
            )
        if user.status == "DELETED" or user.deleted_at is not None:
            return user
        application = self.db.scalar(select(RegistrationApplication).where(
            RegistrationApplication.user_id == user.id
        ))
        if not application:
            raise BusinessError(
                "该账号不是上位机注册账号",
                code="MACHINE_NOT_REGISTERED", status_code=409,
            )
        now = utc_now()
        for license_record in self.db.scalars(select(OfflineLicense).where(
            OfflineLicense.user_id == user.id,
            OfflineLicense.status == "ACTIVE",
        )):
            license_record.status = "REVOKED"
            license_record.revoked_at = now
        for session in self.db.scalars(select(LoginSession).where(
            LoginSession.user_id == user.id,
            LoginSession.revoked_at.is_(None),
        )):
            session.revoked_at = now
            session.last_seen_at = now
        user.status = "DELETED"
        user.authorization_generation += 1
        user.deleted_at = now
        user.deleted_by_user_id = admin.id
        user.authorization_revision += 1
        self.audit.add(
            action="ACCOUNT_SOFT_DELETED", actor_user_id=admin.id,
            object_type="USER", object_id=user.public_id,
            detail={"deleted_at": now.isoformat()},
        )
        self.db.commit()
        return user
