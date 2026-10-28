"""集中生成许可证版本，注册审批和账号调整共用同一实现。"""

import hashlib

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey

from app.core.license_keys import license_private_key
from app.core.time import ensure_utc, utc_now
from app.db.models.license import OfflineLicense
from app.repositories.registrations import RegistrationRepository
from app.services.errors import BusinessError
from app.services.license_crypto import issue_encrypted_license
from app.services.offline_password import hash_offline_password
from app.services.signing_payload import canonical_payload


ROLE_PERMISSIONS = {
    "USER": ["flash.execute", "records.read.own"],
    "ADMIN": ["flash.execute", "records.read.own", "app.switch"],
}


class LicenseIssuer:
    """封装 LicenseIssuer 相关状态与操作。"""
    def __init__(self, db):
        """初始化 LicenseIssuer，保存依赖并建立默认状态。"""
        self.db = db
        self.registrations = RegistrationRepository(db)

    def issue(
        self, user, application, role: str, starts_at, expires_at,
        offline_password: str | None = None,
    ) -> OfflineLicense:
        """生成、加密并签名一份离线许可证。"""
        from .account_license_issuer import has_account_license, issue_account
        if not application.machine_id or has_account_license(self.db, user.id):
            return issue_account(self.db, user, application, role, starts_at, expires_at)
        now = utc_now()
        # 每次签发新许可证都推进账号全局代数，使此前所有许可证永久失效。
        user.authorization_generation = int(user.authorization_generation or 0) + 1
        self.db.flush()
        starts_at, expires_at = ensure_utc(starts_at), ensure_utc(expires_at)
        previous = self.registrations.active_license(user.id, application.machine_id)
        version = (previous.license_version + 1) if previous else 1
        if previous:
            previous.status = "REVOKED"
            previous.revoked_at = now
        license_record = OfflineLicense(
            application_id=application.id, user_id=user.id,
            machine_id=application.machine_id, license_version=version,
            encrypted_blob=b"pending", payload_sha256="pending",
            not_before=starts_at, expires_at=expires_at,
        )
        self.registrations.add_license(license_record)
        payload = {
            "format": "STM32_CAN_CLOUD_LICENSE_V1",
            "license_id": license_record.public_id,
            "user_id": user.public_id,
            "username": user.username,
            "display_name": user.display_name,
            "role": role,
            "permissions": ROLE_PERMISSIONS[role],
            "machine_id": application.machine_id,
            "not_before": starts_at.isoformat().replace("+00:00", "Z"),
            "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
            "license_version": version,
            "authorization_generation": user.authorization_generation,
            "issued_at": now.isoformat().replace("+00:00", "Z"),
            # 许可证整体已加密签名；独立摘要用于离线校验，不包含密码明文。
            "offline_password_hash": (
                hash_offline_password(offline_password)
                if offline_password is not None else user.password_hash
            ),
        }
        public_key = serialization.load_pem_public_key(
            application.machine_public_key_pem.encode("ascii")
        )
        if not isinstance(public_key, X25519PublicKey):
            raise BusinessError("申请中的电脑公钥无效", code="INVALID_MACHINE_KEY")
        blob = issue_encrypted_license(payload, public_key, license_private_key())
        license_record.encrypted_blob = blob
        license_record.payload_sha256 = hashlib.sha256(canonical_payload(payload)).hexdigest()
        return license_record
