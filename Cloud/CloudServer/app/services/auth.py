"""账号注册、登录与令牌刷新用例。"""

import base64
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh_token,
    normalize_username,
    verify_password,
)
from app.core.time import ensure_utc, utc_now
from app.db.models.organization import Organization
from app.db.models.license import RegistrationApplication
from app.db.models.authorization import AuthorizationRequest
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.authorizations import AuthorizationRepository
from app.repositories.sessions import SessionRepository
from app.repositories.users import UserRepository
from app.repositories.registrations import RegistrationRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.users import UserView
from app.services.errors import BusinessError
from app.services.roles import USER, account_can_login
from app.services.authorization_state import signed_authorization_state
from app.services.license_issuer import LicenseIssuer


class AuthService:
    """集中实现 Auth 相关业务规则与流程。"""
    def __init__(self, db: Session):
        """初始化 AuthService，保存依赖并建立默认状态。"""
        self.db = db
        self.users = UserRepository(db)
        self.sessions = SessionRepository(db)
        self.audit = AuditRepository(db)
        self.authorizations = AuthorizationRepository(db)
        self.registrations = RegistrationRepository(db)

    def register(self, payload: RegisterRequest, ip_address: str | None) -> User:
        """向服务器提交账号注册申请。"""
        normalized = normalize_username(payload.username)
        if self.users.by_normalized_username(normalized):
            raise BusinessError("账号已存在", code="USERNAME_EXISTS", status_code=409)

        organization = self.db.query(Organization).filter_by(name="Default").one()
        user = User(
            organization_id=organization.id,
            username=payload.username.strip(),
            username_normalized=normalized,
            display_name=payload.display_name.strip(),
            password_hash=hash_password(payload.password),
            role=USER,
            status="PENDING_REVIEW",
        )
        try:
            self.users.add(user)
            authorization = self.authorizations.add(
                AuthorizationRequest(
                    request_type="REGISTER",
                    user_id=user.id,
                    requested_expires_at=utc_now()
                    + timedelta(days=payload.authorization_days),
                )
            )
            self.audit.add(
                action="USER_REGISTERED",
                actor_user_id=user.id,
                object_type="USER",
                object_id=user.public_id,
                ip_address=ip_address,
                detail={"authorization_request_id": authorization.public_id},
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise BusinessError(
                "账号已被其他请求注册", code="USERNAME_EXISTS", status_code=409
            ) from exc
        return user

    def login(self, payload: LoginRequest, ip_address: str | None) -> TokenResponse:
        """处理login对应的业务流程。"""
        user = self.users.by_normalized_username(normalize_username(payload.username))
        if not user or not verify_password(payload.password, user.password_hash):
            self.audit.add(
                action="LOGIN_FAILED", result="FAILED", ip_address=ip_address
            )
            self.db.commit()
            raise BusinessError("账号或密码错误", code="INVALID_CREDENTIALS", status_code=401)
        if not account_can_login(user.status, user.deleted_at):
            raise BusinessError(
                "账号当前不可登录", code="USER_NOT_ACTIVE", status_code=403,
                details={"authorization_state": signed_authorization_state(
                    user, payload.machine_public_id or ""
                )},
            )
        now = utc_now()
        if (
            user.authorization_starts_at
            and ensure_utc(user.authorization_starts_at) > now
        ):
            raise BusinessError("账号授权尚未生效", code="AUTHORIZATION_NOT_STARTED", status_code=403)
        if (
            user.authorization_expires_at
            and ensure_utc(user.authorization_expires_at) <= now
        ):
            raise BusinessError("账号授权已到期", code="AUTHORIZATION_EXPIRED", status_code=403)

        raw_refresh, refresh_hash = create_refresh_token()
        login_session = LoginSession(
            user_id=user.id,
            refresh_token_hash=refresh_hash,
            machine_public_id=payload.machine_public_id,
            expires_at=now + timedelta(days=get_settings().refresh_token_days),
            last_seen_at=now,
        )
        self.sessions.add(login_session)
        access_token, access_expires = create_access_token(user.public_id, login_session.id)
        user.last_login_at = now
        self.audit.add(
            action="LOGIN_SUCCEEDED",
            actor_user_id=user.id,
            object_type="SESSION",
            object_id=login_session.id,
            ip_address=ip_address,
        )
        self.db.commit()
        license_blob = None
        license_record = None
        if payload.account_license or payload.machine_public_id:
            application = self.registrations.by_user_id(user.id)
            if application and payload.account_license:
                from .account_license_issuer import issue_account
                license_record = issue_account(self.db, user, application,
                    "ADMIN" if user.role == "DEVICE_ADMIN" else "USER",
                    user.authorization_starts_at or now, user.authorization_expires_at, reuse=True)
                self.db.commit()
                license_blob = base64.b64encode(license_record.encrypted_blob).decode("ascii")
            elif application and application.machine_id == payload.machine_public_id:
                role = "ADMIN" if user.role == "DEVICE_ADMIN" else "USER"
                license_record = LicenseIssuer(self.db).issue(
                    user, application, role,
                    user.authorization_starts_at or now,
                    user.authorization_expires_at,
                )
                self.db.commit()
                license_blob = base64.b64encode(
                    license_record.encrypted_blob
                ).decode("ascii")
        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_at=access_expires,
            user=UserView.model_validate(user),
            license_base64=license_blob,
            authorization_state=signed_authorization_state(
                user, payload.machine_public_id or "", license_record
            ),
        )

    def refresh(self, raw_refresh: str) -> TokenResponse:
        """使用刷新令牌换取新的访问令牌。"""
        login_session = self.sessions.by_refresh_hash(hash_refresh_token(raw_refresh))
        now = utc_now()
        if (
            not login_session
            or login_session.revoked_at is not None
            or ensure_utc(login_session.expires_at) <= now
        ):
            raise BusinessError("刷新令牌无效或已过期", code="INVALID_REFRESH", status_code=401)
        user = self.db.get(User, login_session.user_id)
        if not user or not account_can_login(user.status, user.deleted_at):
            raise BusinessError("账号当前不可登录", code="USER_NOT_ACTIVE", status_code=403)
        if (
            user.authorization_expires_at
            and ensure_utc(user.authorization_expires_at) <= now
        ):
            login_session.revoked_at = now
            self.db.commit()
            raise BusinessError(
                "账号授权到期", code="AUTHORIZATION_EXPIRED", status_code=403
            )

        # 刷新令牌轮换：旧令牌立即失效，降低泄漏后的重放风险。
        new_raw, new_hash = create_refresh_token()
        login_session.refresh_token_hash = new_hash
        access_token, access_expires = create_access_token(user.public_id, login_session.id)
        self.db.commit()
        return TokenResponse(
            access_token=access_token,
            refresh_token=new_raw,
            expires_at=access_expires,
            user=UserView.model_validate(user),
        )

    def heartbeat(self, login_session):
        """刷新在线状态，并返回账号最新授权期限及当前有效许可证。"""
        from app.schemas.auth import HeartbeatResponse

        now = utc_now()
        user = self.db.get(User, login_session.user_id)
        if not user or not account_can_login(user.status, user.deleted_at):
            login_session.revoked_at = now
            self.db.commit()
            raise BusinessError(
                "账号当前不可登录", code="USER_NOT_ACTIVE", status_code=403
            )
        if (
            user.authorization_expires_at
            and ensure_utc(user.authorization_expires_at) <= now
        ):
            login_session.revoked_at = now
            self.db.commit()
            raise BusinessError(
                "账号授权到期", code="AUTHORIZATION_EXPIRED", status_code=403
            )
        login_session.last_seen_at = now
        license_blob = None
        license_record = None
        from .account_license_issuer import active_account_license
        license_record = active_account_license(self.db, user.id)
        if license_record is None and login_session.machine_public_id:
            license_record = self.registrations.active_license(
                user.id, login_session.machine_public_id
            )
        if license_record:
            license_blob = base64.b64encode(license_record.encrypted_blob).decode("ascii")
        self.db.commit()
        return HeartbeatResponse(
            user=UserView.model_validate(user), license_base64=license_blob,
            authorization_state=signed_authorization_state(
                user, login_session.machine_public_id or "", license_record
            ),
        )
