"""服务器账号级许可证签发/复用；多台电脑登录共享同一代授权。"""
import hashlib
from sqlalchemy import select
from app.core.time import ensure_utc, utc_now
from app.core.license_keys import license_private_key
from app.db.models.license import OfflineLicense
from app.db.models.user import User
from app.services.account_license import FORMAT, MAGIC, issue_account_license, decode_account_license, canonical
from app.services.errors import BusinessError


def active_account_license(db, user_id):
    """只查询账号级记录，机器ID为空是存储兼容值，不是通配机器权限。"""
    return db.scalar(select(OfflineLicense).where(OfflineLicense.user_id == user_id,
        OfflineLicense.machine_id == "", OfflineLicense.status == "ACTIVE")
        .order_by(OfflineLicense.license_version.desc()))


def has_account_license(db, user_id):
    """旧账号一旦转为共享授权，撤销再激活也不退回原机器绑定格式。"""
    return db.scalar(select(OfflineLicense.id).where(OfflineLicense.user_id == user_id,
        OfflineLicense.machine_id == "").limit(1)) is not None


def issue_account(db, user, application, role, starts_at, expires_at, *, reuse=False):
    """登录复用当前代；管理员修改权限/密码时才签发新代并撤销旧许可证。"""
    # MySQL串行化同一账号的首次跨机领取，避免并发登录相互推进代数。
    db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    if reuse:
        # 账号密码验证后到签发锁之间可能已有管理员撤销/改权，再读当前状态。
        now = utc_now()
        if user.status != "ACTIVE" or user.deleted_at:
            raise BusinessError("账号当前不可登录", code="USER_NOT_ACTIVE", status_code=403)
        if not user.authorization_expires_at or ensure_utc(user.authorization_expires_at) <= now:
            raise BusinessError("账号授权已到期", code="AUTHORIZATION_EXPIRED", status_code=403)
        if user.authorization_starts_at and ensure_utc(user.authorization_starts_at) > now:
            raise BusinessError("账号授权尚未生效", code="AUTHORIZATION_NOT_STARTED", status_code=403)
        starts_at = user.authorization_starts_at or starts_at
        expires_at = user.authorization_expires_at
        role = "ADMIN" if user.role == "DEVICE_ADMIN" else "USER"
    starts_at, expires_at = ensure_utc(starts_at), ensure_utc(expires_at)
    previous = active_account_license(db, user.id)
    if reuse and previous and user.authorization_starts_at is None:
        starts_at = ensure_utc(previous.not_before)
    signing = license_private_key()
    if reuse and previous:
        payload, _state = decode_account_license(previous.encrypted_blob, signing.public_key())
        if (payload["authorization_generation"] == user.authorization_generation
                and payload["role"] == role and ensure_utc(previous.not_before) == starts_at
                and ensure_utc(previous.expires_at) == expires_at):
            return previous
    now = utc_now()
    user.authorization_generation = int(user.authorization_generation or 0) + 1
    # 一个账号只有当前一代；遗留机器许可证仍留在历史中，标记撤销。
    for old in db.scalars(select(OfflineLicense).where(
            OfflineLicense.user_id == user.id, OfflineLicense.status == "ACTIVE")):
        old.status, old.revoked_at = "REVOKED", now
    version = previous.license_version + 1 if previous else 1
    record = OfflineLicense(application_id=application.id, user_id=user.id,
        machine_id="", license_version=version, encrypted_blob=b"pending", payload_sha256="pending",
        not_before=starts_at, expires_at=expires_at)
    db.add(record)
    db.flush()
    payload = {"format": FORMAT, "authorization_scope": "ACCOUNT", "license_id": record.public_id,
        "user_id": user.public_id, "username": user.username, "display_name": user.display_name,
        "role": role, "permissions": ["flash.execute", "records.read.own"] + (["app.switch"] if role == "ADMIN" else []),
        "not_before": starts_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "issued_at": now.isoformat().replace("+00:00", "Z"), "license_version": version,
        "authorization_generation": user.authorization_generation, "offline_password_hash": user.password_hash}
    record.encrypted_blob = issue_account_license(payload, signing)
    record.payload_sha256 = hashlib.sha256(canonical(payload)).hexdigest()
    return record
