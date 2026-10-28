"""在线注册申请、状态查询和一次性许可证领取。"""

from __future__ import annotations

import base64
import hashlib

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, normalize_username
from app.core.time import ensure_utc, utc_now
from app.db.models.license import RegistrationApplication
from app.db.models.organization import Organization
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.registrations import RegistrationRepository
from app.repositories.users import UserRepository
from app.schemas.registration import (
    LicenseClaim,
    LicenseDownload,
    RegistrationAccepted,
    RegistrationApply,
    RegistrationStatus,
    RegistrationStatusRequest,
)
from app.services.errors import BusinessError
from app.services.registration_tokens import create_claim_token, verify_claim_token
from app.services.roles import USER
from app.services.authorization_state import signed_authorization_state


class RegistrationService:
    """集中实现 Registration 相关业务规则与流程。"""
    def __init__(self, db: Session):
        """初始化 RegistrationService，保存依赖并建立默认状态。"""
        self.db = db
        self.users = UserRepository(db)
        self.registrations = RegistrationRepository(db)
        self.audit = AuditRepository(db)

    @staticmethod
    def validate_machine_key(pem: str) -> None:
        """校验validate machine key相关数据或处理结果。"""
        try:
            key = serialization.load_pem_public_key(pem.encode("ascii"))
        except (ValueError, UnicodeError) as exc:
            raise BusinessError("电脑公钥格式无效", code="INVALID_MACHINE_KEY") from exc
        if not isinstance(key, X25519PublicKey):
            raise BusinessError("电脑公钥必须为 X25519", code="INVALID_MACHINE_KEY")

    def apply(self, payload: RegistrationApply) -> RegistrationAccepted:
        """创建或保存apply相关数据或处理结果。"""
        normalized = normalize_username(payload.username)
        if payload.machine_id:
            self.validate_machine_key(payload.machine_public_key_pem)
        elif payload.machine_public_key_pem:
            raise BusinessError("账号级注册无需电脑公钥", code="INVALID_MACHINE_KEY")
        existing_user = self.users.by_normalized_username(normalized)
        if existing_user:
            if existing_user.status != "REJECTED":
                raise BusinessError(
                    "账号已存在或正在审核", code="USERNAME_EXISTS", status_code=409
                )
            return self._reapply_rejected(existing_user, payload)
        organization = self.db.query(Organization).filter_by(name="Default").one()
        raw_token, token_digest = create_claim_token()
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
            application = self.registrations.add_application(
                RegistrationApplication(
                    user_id=user.id,
                    machine_id=payload.machine_id,
                    machine_name=payload.machine_name,
                    machine_public_key_pem=payload.machine_public_key_pem,
                    claim_token_digest=token_digest,
                )
            )
            self.audit.add(
                action="REGISTRATION_APPLIED",
                actor_user_id=user.id,
                object_type="REGISTRATION_APPLICATION",
                object_id=application.public_id,
                detail={"machine_id": payload.machine_id},
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise BusinessError("账号已存在或正在审核", code="USERNAME_EXISTS", status_code=409) from exc
        return RegistrationAccepted(
            application_id=application.public_id,
            claim_token=raw_token,
            status=application.status,
        )

    def _reapply_rejected(
        self, user: User, payload: RegistrationApply
    ) -> RegistrationAccepted:
        """重置被拒绝的申请，使相同账号可以修正信息后重新进入审核队列。"""
        application = self.registrations.by_user_id(user.id)
        if not application or application.status != "REJECTED":
            raise BusinessError(
                "账号状态异常，无法重新申请", code="INVALID_REAPPLY_STATE",
                status_code=409,
            )
        raw_token, token_digest = create_claim_token()
        user.display_name = payload.display_name.strip()
        user.password_hash = hash_password(payload.password)
        user.status = "PENDING_REVIEW"
        user.authorization_starts_at = None
        user.authorization_expires_at = None
        application.machine_id = payload.machine_id
        application.machine_name = payload.machine_name
        application.machine_public_key_pem = payload.machine_public_key_pem
        application.claim_token_digest = token_digest
        application.status = "PENDING_REVIEW"
        application.requested_at = utc_now()
        application.reviewed_by = None
        application.reviewed_at = None
        application.rejection_reason = None
        application.claimed_at = None
        self.audit.add(
            action="REGISTRATION_REAPPLIED",
            actor_user_id=user.id,
            object_type="REGISTRATION_APPLICATION",
            object_id=application.public_id,
            detail={"machine_id": payload.machine_id},
        )
        self.db.commit()
        return RegistrationAccepted(
            application_id=application.public_id,
            claim_token=raw_token,
            status=application.status,
        )

    def _authenticate_application(
        self, public_id: str, payload: RegistrationStatusRequest
    ) -> RegistrationApplication:
        """执行authenticate application内部辅助逻辑。"""
        application = self.registrations.by_public_id(public_id)
        if (
            not application
            or application.machine_id != payload.machine_id
            or not verify_claim_token(payload.claim_token, application.claim_token_digest)
        ):
            raise BusinessError("申请编号或领取凭证无效", code="INVALID_CLAIM", status_code=403)
        return application

    def status(
        self, public_id: str, payload: RegistrationStatusRequest
    ) -> RegistrationStatus:
        """处理status对应的业务流程。"""
        application = self._authenticate_application(public_id, payload)
        user = self.db.get(User, application.user_id)
        from .account_license_issuer import active_account_license
        license_record = active_account_license(self.db, user.id) or self.registrations.active_license(user.id, application.machine_id)
        return RegistrationStatus(
            application_id=application.public_id,
            status=application.status,
            rejection_reason=application.rejection_reason,
            authorization_expires_at=user.authorization_expires_at,
            license_ready=license_record is not None and application.claimed_at is None,
        )

    def claim(self, public_id: str, payload: LicenseClaim) -> LicenseDownload:
        """处理claim对应的业务流程。"""
        application = self._authenticate_application(public_id, payload)
        if application.claimed_at is not None:
            raise BusinessError("许可证已经领取", code="LICENSE_ALREADY_CLAIMED", status_code=409)
        if application.status != "APPROVED":
            raise BusinessError("申请尚未批准", code="LICENSE_NOT_READY", status_code=409)
        from .account_license_issuer import active_account_license
        license_record = active_account_license(self.db, application.user_id) or self.registrations.active_license(
            application.user_id, application.machine_id
        )
        if not license_record:
            raise BusinessError("许可证尚未生成", code="LICENSE_NOT_READY", status_code=409)
        application.claimed_at = utc_now()
        application.status = "CLAIMED"
        user = self.db.get(User, application.user_id)
        if user and user.status == "PENDING_LICENSE_CLAIM":
            user.status = "ACTIVE"
        self.audit.add(
            action="OFFLINE_LICENSE_CLAIMED",
            actor_user_id=application.user_id,
            object_type="OFFLINE_LICENSE",
            object_id=license_record.public_id,
            detail={"machine_id": application.machine_id},
        )
        self.db.commit()
        return LicenseDownload(
            file_name=f"{license_record.public_id}.canlic",
            license_base64=base64.b64encode(license_record.encrypted_blob).decode("ascii"),
            expires_at=ensure_utc(license_record.expires_at),
            authorization_state=signed_authorization_state(
                user, application.machine_id, license_record
            ),
        )
