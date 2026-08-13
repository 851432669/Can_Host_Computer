"""账号、目录管理和升级追溯相关的 FastAPI 路由。

系统有意保留两类升级记录：FlashRecord 用于当前本地 GUI 烧录追溯；UpgradeJob
用于未来正式流程，包含已审批固件、一机一密和服务器授权票据。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import secrets
import struct
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .dependencies import current_user, require_permission
from .models import (
    AuditLog, AuthVerificationCode, Device, DeviceSecret, FirmwareArtifact, FlashRecord,
    FirmwareVersion, LoginSession, Machine, Organization, Product, Role,
    UpgradeEvent, UpgradeJob, User, UserRole, beijing_now_text, utcnow,
)
from .schemas import (
    AuthCodeRequest, AuthCodeResponse, CompleteRequest, DeviceCreate,
    DeviceSummary, FailRequest, FirmwareCreate, FirmwareSummary, FlashRecordCreate,
    FlashRecordFinish, FlashRecordSummary, LoginRequest,
    MachineCreate, MachineSummary, ProgressRequest, RefreshRequest,
    RegisterRequest, ResetPasswordRequest, TokenResponse,
    UpgradeAuthorization, UpgradeAuthorizeRequest, UserSummary,
)
from .security import (
    create_access_token, decrypt_device_secret, encrypt_device_secret,
    hash_password, new_refresh_token, refresh_token_hash, validate_password,
    verification_code_hash, verify_password,
)
from .ticket import TicketFields, build_ticket


router = APIRouter(prefix="/api")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def audit(db: Session, user: User | None, action: str, request: Request,
          object_type: str | None = None, object_id: str | None = None,
          result: str = "SUCCESS", detail: dict | None = None) -> None:
    db.add(AuditLog(
        organization_id=user.organization_id if user else None,
        actor_user_id=user.id if user else None,
        action=action,
        object_type=object_type,
        object_id=object_id,
        result=result,
        ip_address=request.client.host if request.client else None,
        detail=detail or {},
    ))


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """校验账号凭据，执行登录锁定策略，并创建可刷新的服务器会话。"""
    user = db.scalar(select(User).where(User.username == payload.username))
    now = utcnow()
    if user is not None and user.locked_until is not None:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            audit(db, user, "AUTH_LOGIN", request, result="LOCKED")
            db.commit()
            raise HTTPException(status.HTTP_423_LOCKED, "account is temporarily locked")
    if user is None or user.status != "ACTIVE" or not verify_password(payload.password, user.password_hash):
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= 5:
                user.locked_until = now + timedelta(minutes=15)
        audit(db, user, "AUTH_LOGIN", request, result="FAILED")
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid username or password")
    machine = None
    if payload.machine_public_id:
        machine = db.scalar(select(Machine).where(Machine.public_id == payload.machine_public_id))
        if machine is None or machine.organization_id != user.organization_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "machine is not registered")
    raw_refresh, token_hash = new_refresh_token()
    session = LoginSession(
        user_id=user.id,
        machine_id=machine.id if machine else None,
        refresh_token_hash=token_hash,
        expires_at=utcnow() + timedelta(days=settings.refresh_days),
    )
    db.add(session)
    db.flush()
    access, access_expires = create_access_token(user.public_id, session.id)
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    audit(db, user, "AUTH_LOGIN", request)
    db.commit()
    return TokenResponse(access_token=access, refresh_token=raw_refresh, expires_at=access_expires)


@router.post("/auth/code", response_model=AuthCodeResponse)
def request_auth_code(payload: AuthCodeRequest, request: Request,
                      db: Session = Depends(get_db)):
    """签发短期单次验证码，且不泄露待重置账号是否真实存在。

    正式上线后应通过邮件或其他可信通道发送验证码。
    """
    email = payload.email.strip().lower()
    username = payload.username.strip()
    user = None
    if payload.purpose == "REGISTER":
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "email is already registered")
        if db.scalar(select(User.id).where(User.username == username)) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "username is already registered")
    else:
        user = db.scalar(select(User).where(
            User.username == username, User.email == email, User.status == "ACTIVE"
        ))

    latest = db.scalar(select(AuthVerificationCode).where(
        AuthVerificationCode.purpose == payload.purpose,
        AuthVerificationCode.email == email,
        AuthVerificationCode.username == username,
    ).order_by(AuthVerificationCode.id.desc()).limit(1))
    if latest is not None and (utcnow() - _aware(latest.created_at)).total_seconds() < 60:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "please wait 60 seconds before requesting another code")

    # 对不存在的账号也返回相同重置结果，防止攻击者枚举用户名和邮箱。
    if payload.purpose == "RESET" and user is None:
        audit(db, None, "AUTH_RESET_CODE", request, result="IGNORED")
        db.commit()
        return AuthCodeResponse(message="if the account matches, a code has been sent")

    for old in db.scalars(select(AuthVerificationCode).where(
        AuthVerificationCode.purpose == payload.purpose,
        AuthVerificationCode.email == email,
        AuthVerificationCode.username == username,
        AuthVerificationCode.consumed_at.is_(None),
    )):
        old.consumed_at = utcnow()
    code = f"{secrets.randbelow(1000000):06d}"
    db.add(AuthVerificationCode(
        purpose=payload.purpose, username=username, email=email,
        code_hash=verification_code_hash(payload.purpose, email, code),
        expires_at=utcnow() + timedelta(minutes=10),
    ))
    audit(db, user, f"AUTH_{payload.purpose}_CODE", request)
    db.commit()
    return AuthCodeResponse(
        message="verification code issued",
        development_code=code if settings.auth_dev_return_codes else None,
    )


def _consume_auth_code(db: Session, purpose: str, username: str | None,
                       email: str, raw_code: str) -> AuthVerificationCode:
    """锁定并消费最新有效验证码，同时累计错误尝试次数。"""
    row = db.scalar(select(AuthVerificationCode).where(
        AuthVerificationCode.purpose == purpose,
        AuthVerificationCode.email == email,
        AuthVerificationCode.username == username,
        AuthVerificationCode.consumed_at.is_(None),
    ).order_by(AuthVerificationCode.id.desc()).with_for_update())
    if row is None or _aware(row.expires_at) <= utcnow() or row.attempts >= 5:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "verification code is invalid or expired")
    if row.code_hash != verification_code_hash(purpose, email, raw_code):
        row.attempts += 1
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "verification code is invalid or expired")
    row.consumed_at = utcnow()
    return row


@router.post("/auth/register", response_model=UserSummary)
def register(payload: RegisterRequest, request: Request,
             db: Session = Depends(get_db)):
    username = payload.username.strip()
    email = payload.email.strip().lower()
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "username is already registered")
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "email is already registered")
    try:
        validate_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    _consume_auth_code(db, "REGISTER", username, email, payload.verification_code)
    organization = db.scalar(select(Organization).where(
        Organization.name == settings.registration_organization,
        Organization.status == "ACTIVE",
    ))
    role = db.scalar(select(Role).where(Role.code == "OPERATOR"))
    if organization is None or role is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "registration organization or OPERATOR role is not initialized")
    user = User(
        organization_id=organization.id, username=username, email=email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password), status="ACTIVE",
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    audit(db, user, "AUTH_REGISTER", request, "user", user.public_id)
    db.commit()
    return user


@router.post("/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request,
                   db: Session = Depends(get_db)):
    username = payload.username.strip()
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(
        User.username == username, User.email == email, User.status == "ACTIVE"
    ))
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "verification code is invalid or expired")
    try:
        validate_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    _consume_auth_code(db, "RESET", username, email, payload.verification_code)
    user.password_hash = hash_password(payload.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    for session in db.scalars(select(LoginSession).where(
        LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None),
    )):
        session.revoked_at = utcnow()
    audit(db, user, "AUTH_PASSWORD_RESET", request, "user", user.public_id)
    db.commit()
    return {"message": "password changed; existing sessions revoked"}


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    session = db.scalar(select(LoginSession).where(
        LoginSession.refresh_token_hash == refresh_token_hash(payload.refresh_token)
    ))
    if session is None or session.revoked_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid refresh token")
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh token expired")
    user = db.get(User, session.user_id)
    if user is None or user.status != "ACTIVE":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user is not active")
    session.revoked_at = utcnow()
    raw_refresh, token_hash = new_refresh_token()
    replacement = LoginSession(
        user_id=user.id, machine_id=session.machine_id,
        refresh_token_hash=token_hash,
        expires_at=utcnow() + timedelta(days=settings.refresh_days),
    )
    db.add(replacement)
    db.flush()
    access, access_expires = create_access_token(user.public_id, replacement.id)
    db.commit()
    return TokenResponse(access_token=access, refresh_token=raw_refresh, expires_at=access_expires)


@router.get("/auth/me", response_model=UserSummary)
def me(user: User = Depends(current_user)):
    return user


@router.post("/machines", response_model=MachineSummary)
def register_machine(payload: MachineCreate, request: Request,
                     user: User = Depends(require_permission("machine.register")),
                     db: Session = Depends(get_db)):
    machine = Machine(
        organization_id=user.organization_id,
        machine_name=payload.machine_name,
        os_info=payload.os_info,
        certificate_public_key=payload.certificate_public_key,
        registered_by=user.id,
        last_seen_at=utcnow(),
    )
    db.add(machine)
    db.flush()
    audit(db, user, "MACHINE_REGISTER", request, "machine", machine.public_id)
    db.commit()
    return machine


@router.get("/machines", response_model=list[MachineSummary])
def list_machines(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Machine).where(
        Machine.organization_id == user.organization_id
    ).order_by(Machine.id.desc())))


@router.get("/products")
def list_products(user: User = Depends(current_user), db: Session = Depends(get_db)):
    del user
    return [{"id": row.id, "product_code": row.product_code,
             "product_name": row.product_name,
             "flash_layout_version": row.flash_layout_version}
            for row in db.scalars(select(Product).where(Product.status == "ACTIVE"))]


@router.post("/devices", response_model=DeviceSummary)
def create_device(payload: DeviceCreate, request: Request,
                  user: User = Depends(require_permission("device.register")),
                  db: Session = Depends(get_db)):
    """登记 STM32 身份，并加密保存设备 AES/HMAC 密钥。"""
    uid = payload.device_uid.lower()
    if db.scalar(select(Device).where(Device.device_uid == uid)):
        raise HTTPException(status.HTTP_409_CONFLICT, "device UID already exists")
    if payload.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "cross-organization registration denied")
    if db.get(Product, payload.product_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "product not found")
    device = Device(
        organization_id=payload.organization_id, product_id=payload.product_id,
        device_uid=uid, serial_number=payload.serial_number,
        hardware_revision=payload.hardware_revision,
    )
    db.add(device)
    db.flush()
    db.add(DeviceSecret(
        device_id=device.id,
        encrypted_aes_key=encrypt_device_secret(bytes.fromhex(payload.aes_key_hex), uid),
        encrypted_hmac_key=encrypt_device_secret(bytes.fromhex(payload.hmac_key_hex), uid),
    ))
    audit(db, user, "DEVICE_REGISTER", request, "device", device.public_id)
    db.commit()
    return device


@router.get("/devices", response_model=list[DeviceSummary])
def list_devices(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Device).where(
        Device.organization_id == user.organization_id
    ).order_by(Device.id.desc())))


@router.post("/firmware", response_model=FirmwareSummary)
def create_firmware(payload: FirmwareCreate, request: Request,
                    user: User = Depends(require_permission("firmware.upload")),
                    db: Session = Depends(get_db)):
    product = db.get(Product, payload.product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "product not found")
    version = FirmwareVersion(**payload.model_dump(), created_by=user.id)
    db.add(version)
    db.flush()
    audit(db, user, "FIRMWARE_CREATE", request, "firmware", version.public_id)
    db.commit()
    return version


@router.get("/firmware", response_model=list[FirmwareSummary])
def list_firmware(user: User = Depends(current_user), db: Session = Depends(get_db)):
    del user
    return list(db.scalars(select(FirmwareVersion).order_by(
        FirmwareVersion.id.desc()
    )))


@router.post("/firmware/{firmware_public_id}/artifacts")
async def upload_artifact(
    firmware_public_id: str,
    request: Request,
    slot: str = Form(..., pattern="^[AB]$"),
    file: UploadFile = File(...),
    user: User = Depends(require_permission("firmware.upload")),
    db: Session = Depends(get_db),
):
    version = db.scalar(select(FirmwareVersion).where(
        FirmwareVersion.public_id == firmware_public_id
    ))
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "firmware version not found")
    if version.status not in ("DRAFT", "TESTING"):
        raise HTTPException(status.HTTP_409_CONFLICT, "approved firmware artifacts are immutable")
    content = await file.read(0xB000 + 1)
    if not 8 <= len(content) <= 0xB000:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "BIN size must be 8..45056 bytes")
    stack, reset = struct.unpack_from("<II", content)
    linked_address = 0x08008000 if slot == "A" else 0x08013000
    if not (linked_address <= (reset & ~1) < linked_address + 0xB000) or not (reset & 1):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "BIN vector does not match slot")
    folder = settings.firmware_storage / str(version.product_id) / version.version_name
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"app_{slot.lower()}.bin"
    destination.write_bytes(content)
    artifact = db.scalar(select(FirmwareArtifact).where(
        FirmwareArtifact.firmware_version_id == version.id,
        FirmwareArtifact.slot == slot,
        FirmwareArtifact.file_format == "BIN",
    ))
    values = dict(
        storage_path=str(destination.relative_to(settings.firmware_storage.parent)),
        file_size=len(content), linked_address=linked_address,
        sha256=hashlib.sha256(content).hexdigest(),
        crc32=binascii.crc32(content) & 0xFFFFFFFF,
        vector_stack=stack, vector_reset=reset,
    )
    if artifact is None:
        artifact = FirmwareArtifact(
            firmware_version_id=version.id, slot=slot, file_format="BIN", **values
        )
        db.add(artifact)
    else:
        for key, value in values.items():
            setattr(artifact, key, value)
    audit(db, user, "FIRMWARE_ARTIFACT_UPLOAD", request, "firmware", version.public_id,
          detail={"slot": slot, "sha256": values["sha256"]})
    db.commit()
    return {"slot": slot, **values}


@router.post("/firmware/{firmware_public_id}/approve", response_model=FirmwareSummary)
def approve_firmware(firmware_public_id: str, request: Request,
                     user: User = Depends(require_permission("firmware.approve")),
                     db: Session = Depends(get_db)):
    """只有同时具备正确链接的 A/B 固件文件时才允许审批版本。"""
    version = db.scalar(select(FirmwareVersion).where(
        FirmwareVersion.public_id == firmware_public_id
    ))
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "firmware version not found")
    slots = set(db.scalars(select(FirmwareArtifact.slot).where(
        FirmwareArtifact.firmware_version_id == version.id
    )))
    if slots != {"A", "B"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "both App A and App B artifacts are required")
    version.status = "APPROVED"
    version.approved_by = user.id
    version.approved_at = utcnow()
    audit(db, user, "FIRMWARE_APPROVE", request, "firmware", version.public_id)
    db.commit()
    return version


@router.post("/upgrades/authorize", response_model=UpgradeAuthorization)
def authorize_upgrade(payload: UpgradeAuthorizeRequest, request: Request,
                      user: User = Depends(require_permission("upgrade.authorize")),
                      db: Session = Depends(get_db)):
    """为非活动 App 槽位创建一条正式升级授权任务。"""
    device = db.scalar(select(Device).where(
        Device.device_uid == payload.device_uid.lower()
    ).with_for_update())
    version = db.scalar(select(FirmwareVersion).where(
        FirmwareVersion.public_id == payload.firmware_public_id
    ))
    if device is None or device.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    if version is None or version.status != "APPROVED" or version.product_id != device.product_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "firmware is not approved for this device")
    active = db.scalar(select(UpgradeJob.id).where(
        UpgradeJob.device_id == device.id,
        UpgradeJob.status.in_(("AUTHORIZED", "FLASHING", "INTERRUPTED", "VERIFYING")),
    ))
    if active:
        raise HTTPException(status.HTTP_409_CONFLICT, "device already has an unfinished upgrade job")
    target_slot = "B" if device.active_slot == "A" else "A"
    artifact = db.scalar(select(FirmwareArtifact).where(
        FirmwareArtifact.firmware_version_id == version.id,
        FirmwareArtifact.slot == target_slot,
        FirmwareArtifact.file_format == "BIN",
    ))
    secret = db.get(DeviceSecret, device.id)
    if artifact is None or secret is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "artifact or device key is missing")
    machine = None
    if payload.machine_public_id:
        machine = db.scalar(select(Machine).where(Machine.public_id == payload.machine_public_id))
        if machine is None or machine.organization_id != user.organization_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "machine is not registered")
    highest = db.scalar(select(func.max(UpgradeJob.upgrade_counter)).where(
        UpgradeJob.device_id == device.id
    )) or device.upgrade_counter
    counter = max(highest, device.upgrade_counter) + 1
    job_uuid = str(uuid.uuid4())
    nonce = secrets.token_bytes(16)
    issued = int(datetime.now(timezone.utc).timestamp())
    expires = issued + 30 * 60
    hmac_key = decrypt_device_secret(secret.encrypted_hmac_key, device.device_uid)
    ticket = build_ticket(TicketFields(
        job_uuid=job_uuid, device_uid=device.device_uid,
        firmware_sha256=artifact.sha256, image_size=artifact.file_size,
        firmware_version_code=version.version_code, target_slot=target_slot,
        nonce=nonce, issued_at=issued, expires_at=expires,
        upgrade_counter=counter,
    ), hmac_key)
    job = UpgradeJob(
        job_uuid=job_uuid, organization_id=user.organization_id,
        device_id=device.id, machine_id=machine.id if machine else None,
        operator_user_id=user.id, firmware_version_id=version.id,
        artifact_id=artifact.id, source_slot=device.active_slot,
        target_slot=target_slot, nonce=nonce, firmware_sha256=artifact.sha256,
        image_size=artifact.file_size, image_crc32=artifact.crc32,
        upgrade_counter=counter, ticket=ticket,
    )
    db.add(job)
    db.flush()
    db.add(UpgradeEvent(upgrade_job_id=job.id, sequence_number=1,
                        event_type="TICKET_ISSUED", detail={"counter": counter}))
    audit(db, user, "UPGRADE_AUTHORIZE", request, "upgrade_job", job_uuid,
          detail={"device_uid": device.device_uid, "target_slot": target_slot})
    db.commit()
    return UpgradeAuthorization(
        job_uuid=job_uuid, target_slot=target_slot, nonce_hex=nonce.hex(),
        upgrade_counter=counter, ticket_base64=base64.b64encode(ticket).decode("ascii"),
        artifact_path=artifact.storage_path, artifact_sha256=artifact.sha256,
    )


def _owned_job(db: Session, job_uuid: str, user: User) -> UpgradeJob:
    job = db.scalar(select(UpgradeJob).where(UpgradeJob.job_uuid == job_uuid))
    if job is None or job.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "upgrade job not found")
    return job


@router.get("/upgrades/{job_uuid}")
def get_upgrade(job_uuid: str, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    job = _owned_job(db, job_uuid, user)
    return {
        "job_uuid": job.job_uuid, "status": job.status,
        "source_slot": job.source_slot, "target_slot": job.target_slot,
        "upgrade_counter": job.upgrade_counter,
        "last_progress_packet": job.last_progress_packet,
        "last_progress_bytes": job.last_progress_bytes,
        "created_at": job.created_at, "completed_at": job.completed_at,
        "error_code": job.error_code, "error_message": job.error_message,
    }


def _append_event(db: Session, job: UpgradeJob, event_type: str, **kwargs) -> None:
    sequence = (db.scalar(select(func.max(UpgradeEvent.sequence_number)).where(
        UpgradeEvent.upgrade_job_id == job.id
    )) or 0) + 1
    db.add(UpgradeEvent(upgrade_job_id=job.id, sequence_number=sequence,
                        event_type=event_type, **kwargs))


@router.post("/flash-records", response_model=FlashRecordSummary)
def create_flash_record(payload: FlashRecordCreate, request: Request,
                        user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """GUI 发送擦除或写入命令前，先保存 FLASHING 状态的追溯记录。"""
    uid = payload.device_uid.lower()
    device = db.scalar(select(Device).where(Device.device_uid == uid))
    if device is not None and device.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "device belongs to another organization")
    firmware = None
    if payload.firmware_public_id:
        firmware = db.scalar(select(FirmwareVersion).where(
            FirmwareVersion.public_id == payload.firmware_public_id
        ))
        if firmware is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "firmware version not found")
        if device is not None and firmware.product_id != device.product_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "firmware does not match device product")
    record = FlashRecord(
        organization_id=user.organization_id,
        operator_user_id=user.id,
        operator_username=user.username,
        device_id=device.id if device else None,
        firmware_version_id=firmware.id if firmware else None,
        device_uid=uid,
        can_interface=payload.can_interface,
        can_channel=payload.can_channel,
        can_bitrate=payload.can_bitrate,
        hardware_info=payload.hardware_info,
        source_mode=payload.source_mode,
        app_version_before=payload.app_version_before,
        firmware_version_label=payload.firmware_version_label,
        firmware_app_version_code=payload.firmware_app_version_code,
        firmware_file_name=payload.firmware_file_name,
        firmware_file_format=payload.firmware_file_format,
        firmware_file_size=payload.firmware_file_size,
        firmware_sha256=payload.firmware_sha256.lower(),
        firmware_crc32=payload.firmware_crc32,
    )
    db.add(record)
    db.flush()
    audit(db, user, "FLASH_STARTED", request, "flash_record", record.public_id,
          detail={"device_uid": uid, "file": payload.firmware_file_name})
    db.commit()
    db.refresh(record)
    return record


def _owned_flash_record(db: Session, public_id: str, user: User) -> FlashRecord:
    record = db.scalar(select(FlashRecord).where(FlashRecord.public_id == public_id))
    if record is None or record.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "flash record not found")
    return record


@router.post("/flash-records/{public_id}/finish", response_model=FlashRecordSummary)
def finish_flash_record(public_id: str, payload: FlashRecordFinish, request: Request,
                        user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """一次性结束追溯记录，并在成功后更新已匹配设备的当前状态。"""
    record = _owned_flash_record(db, public_id, user)
    if record.status != "FLASHING":
        raise HTTPException(status.HTTP_409_CONFLICT, "flash record is already finished")
    record.status = payload.status
    record.target_mode = payload.target_mode
    record.app_version_after = payload.app_version_after
    record.error_message = payload.error_message
    record.completed_at = utcnow()
    record.completed_at_beijing = beijing_now_text()
    if payload.status == "SUCCEEDED" and record.device_id is not None:
        device = db.get(Device, record.device_id)
        if device is not None:
            device.last_seen_at = utcnow()
            if payload.active_slot:
                device.active_slot = payload.active_slot
            if record.firmware_version_id is not None:
                device.current_firmware_version_id = record.firmware_version_id
    audit(db, user, "FLASH_SUCCEEDED" if payload.status == "SUCCEEDED" else "FLASH_FAILED",
          request, "flash_record", record.public_id,
          result="SUCCESS" if payload.status == "SUCCEEDED" else "FAILED",
          detail={"device_uid": record.device_uid, "error": payload.error_message})
    db.commit()
    db.refresh(record)
    return record


@router.get("/flash-records", response_model=list[FlashRecordSummary])
def list_flash_records(user: User = Depends(current_user),
                       db: Session = Depends(get_db), limit: int = 100):
    limit = max(1, min(limit, 500))
    return list(db.scalars(select(FlashRecord).where(
        FlashRecord.organization_id == user.organization_id
    ).order_by(FlashRecord.id.desc()).limit(limit)))


@router.post("/upgrades/{job_uuid}/progress")
def report_progress(job_uuid: str, payload: ProgressRequest,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = _owned_job(db, job_uuid, user)
    if job.status not in ("AUTHORIZED", "FLASHING", "INTERRUPTED"):
        raise HTTPException(status.HTTP_409_CONFLICT, "job cannot accept progress")
    job.status = "FLASHING"
    job.started_at = job.started_at or utcnow()
    job.last_progress_packet = payload.packet_number
    job.last_progress_bytes = payload.written_bytes
    _append_event(db, job, "PROGRESS_REPORTED", packet_number=payload.packet_number,
                  written_bytes=payload.written_bytes, detail={})
    db.commit()
    return {"status": job.status}


@router.post("/upgrades/{job_uuid}/complete")
def complete_upgrade(job_uuid: str, payload: CompleteRequest, request: Request,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = _owned_job(db, job_uuid, user)
    if payload.active_slot != job.target_slot:
        raise HTTPException(status.HTTP_409_CONFLICT, "reported active slot does not match job")
    device = db.get(Device, job.device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    job.status = "SUCCEEDED"
    job.ciphertext_sha256 = payload.ciphertext_sha256.lower()
    job.completed_at = utcnow()
    device.active_slot = job.target_slot
    device.current_firmware_version_id = job.firmware_version_id
    device.upgrade_counter = job.upgrade_counter
    _append_event(db, job, "JOB_SUCCEEDED", detail={"active_slot": job.target_slot})
    audit(db, user, "UPGRADE_COMPLETE", request, "upgrade_job", job.job_uuid)
    db.commit()
    return {"status": job.status}


@router.post("/upgrades/{job_uuid}/fail")
def fail_upgrade(job_uuid: str, payload: FailRequest, request: Request,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = _owned_job(db, job_uuid, user)
    job.status = "FAILED"
    job.error_code = payload.error_code
    job.error_message = payload.error_message
    job.completed_at = utcnow()
    _append_event(db, job, "JOB_FAILED", detail=payload.model_dump())
    audit(db, user, "UPGRADE_FAIL", request, "upgrade_job", job.job_uuid,
          result="FAILED", detail=payload.model_dump())
    db.commit()
    return {"status": job.status}


@router.get("/audit")
def list_audit(user: User = Depends(require_permission("audit.read")),
               db: Session = Depends(get_db), limit: int = 100):
    limit = max(1, min(limit, 500))
    rows = db.scalars(select(AuditLog).where(
        AuditLog.organization_id == user.organization_id
    ).order_by(AuditLog.id.desc()).limit(limit))
    return [{
        "id": row.id, "action": row.action, "object_type": row.object_type,
        "object_id": row.object_id, "result": row.result,
        "created_at": row.created_at, "detail": row.detail,
    } for row in rows]
