"""账号、固件和升级历史使用的 SQLAlchemy 持久化模型。

API 对外使用 UUID，数字主键只作为数据库内部细节。设备敏感密钥单独加密保存；
FlashRecord 是烧录操作快照，不能替代约束更严格的服务器授权 UpgradeJob 流程。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Integer, LargeBinary, String,
    Text, UniqueConstraint,
)
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def beijing_now_text() -> str:
    return datetime.now(timezone.utc).astimezone(
        timezone(timedelta(hours=8))
    ).isoformat(timespec="seconds")


def uuid_text() -> str:
    return str(uuid.uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)


# 账号认证与基于角色的权限表。
class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(190), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    organization: Mapped[Organization] = relationship()
    roles: Mapped[list[UserRole]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)


class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), primary_key=True)
    user: Mapped[User] = relationship(back_populates="roles")
    role: Mapped[Role] = relationship()


class LoginSession(Base):
    __tablename__ = "login_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuthVerificationCode(Base):
    __tablename__ = "auth_verification_codes"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    purpose: Mapped[str] = mapped_column(String(16), index=True)
    username: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(190), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Machine(Base, TimestampMixin):
    __tablename__ = "machines"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    machine_name: Mapped[str] = mapped_column(String(120))
    os_info: Mapped[str | None] = mapped_column(String(255))
    certificate_public_key: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    registered_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# 产品、设备身份及每台设备的加密密钥材料。
class Product(Base, TimestampMixin):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    product_code: Mapped[str] = mapped_column(String(80), unique=True)
    product_name: Mapped[str] = mapped_column(String(120))
    hardware_family: Mapped[str] = mapped_column(String(80))
    flash_layout_version: Mapped[str] = mapped_column(String(40), default="AB_44K_V1")
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")


class Device(Base, TimestampMixin):
    __tablename__ = "devices"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    device_uid: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    serial_number: Mapped[str | None] = mapped_column(String(80), unique=True)
    hardware_revision: Mapped[str] = mapped_column(String(40), default="1.0")
    bootloader_version: Mapped[str | None] = mapped_column(String(40))
    protocol_version: Mapped[int] = mapped_column(Integer, default=1)
    active_slot: Mapped[str] = mapped_column(String(1), default="A")
    current_firmware_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("firmware_versions.id"), nullable=True
    )
    upgrade_counter: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeviceSecret(Base):
    __tablename__ = "device_secrets"
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"), primary_key=True)
    key_version: Mapped[int] = mapped_column(Integer, default=1)
    encrypted_aes_key: Mapped[bytes] = mapped_column(LargeBinary(128))
    encrypted_hmac_key: Mapped[bytes] = mapped_column(LargeBinary(160))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# 版本元数据与 A/B 二进制文件分开保存，使两个链接地址不同的镜像归属于
# 同一个经过审批的软件版本。
class FirmwareVersion(Base, TimestampMixin):
    __tablename__ = "firmware_versions"
    __table_args__ = (UniqueConstraint("product_id", "version_code"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    version_name: Mapped[str] = mapped_column(String(40))
    version_code: Mapped[int] = mapped_column(Integer)
    release_channel: Mapped[str] = mapped_column(String(20), default="STABLE")
    release_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True)
    minimum_boot_version: Mapped[str | None] = mapped_column(String(40))
    minimum_hardware_revision: Mapped[str | None] = mapped_column(String(40))
    maximum_hardware_revision: Mapped[str | None] = mapped_column(String(40))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FirmwareArtifact(Base):
    __tablename__ = "firmware_artifacts"
    __table_args__ = (UniqueConstraint("firmware_version_id", "slot", "file_format"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    firmware_version_id: Mapped[int] = mapped_column(ForeignKey("firmware_versions.id"), index=True)
    slot: Mapped[str] = mapped_column(String(1))
    file_format: Mapped[str] = mapped_column(String(8))
    storage_path: Mapped[str] = mapped_column(String(500))
    file_size: Mapped[int] = mapped_column(Integer)
    linked_address: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    crc32: Mapped[int] = mapped_column(BigInteger)
    vector_stack: Mapped[int] = mapped_column(BigInteger)
    vector_reset: Mapped[int] = mapped_column(BigInteger)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class License(Base, TimestampMixin):
    __tablename__ = "licenses"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    license_code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    license_type: Mapped[str] = mapped_column(String(30), default="TRIAL")
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_machines: Mapped[int | None] = mapped_column(Integer)
    max_devices: Mapped[int | None] = mapped_column(Integer)
    max_upgrade_count: Mapped[int | None] = mapped_column(Integer)
    used_upgrade_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)


class LicenseActivation(Base):
    __tablename__ = "license_activations"
    __table_args__ = (UniqueConstraint("license_id", "machine_id", "device_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    license_id: Mapped[int] = mapped_column(ForeignKey("licenses.id"), index=True)
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id"))
    activated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")


# 正式升级授权流程。UpgradeEvent 采用只追加时间线，记录同一服务器授权票据的
# 进度、成功或失败事件。
class UpgradeJob(Base):
    __tablename__ = "upgrade_jobs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_uuid: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True, index=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"), index=True)
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"))
    operator_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    firmware_version_id: Mapped[int] = mapped_column(ForeignKey("firmware_versions.id"))
    artifact_id: Mapped[int] = mapped_column(ForeignKey("firmware_artifacts.id"))
    source_slot: Mapped[str] = mapped_column(String(1))
    target_slot: Mapped[str] = mapped_column(String(1))
    nonce: Mapped[bytes] = mapped_column(LargeBinary(16))
    firmware_sha256: Mapped[str] = mapped_column(String(64))
    ciphertext_sha256: Mapped[str | None] = mapped_column(String(64))
    image_size: Mapped[int] = mapped_column(Integer)
    image_crc32: Mapped[int] = mapped_column(BigInteger)
    upgrade_counter: Mapped[int] = mapped_column(BigInteger)
    ticket: Mapped[bytes] = mapped_column(LargeBinary(256))
    status: Mapped[str] = mapped_column(String(24), default="AUTHORIZED", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    authorized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_progress_bytes: Mapped[int] = mapped_column(Integer, default=0)
    last_progress_packet: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)


class UpgradeEvent(Base):
    __tablename__ = "upgrade_events"
    __table_args__ = (UniqueConstraint("upgrade_job_id", "sequence_number"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    upgrade_job_id: Mapped[int] = mapped_column(ForeignKey("upgrade_jobs.id"), index=True)
    sequence_number: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(50), index=True)
    packet_number: Mapped[int | None] = mapped_column(Integer)
    written_bytes: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    server_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class FlashRecord(Base):
    """每次 GUI 发起 CAN 固件烧写时保存的追溯快照。

    operator_username 和固件元数据特意采用快照保存：即使之后修改账号名或目录
    标签，历史记录仍可读；数字外键则继续用于关系查询。
    """

    __tablename__ = "flash_records"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), default=uuid_text, unique=True, index=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    operator_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    operator_username: Mapped[str | None] = mapped_column(String(80), index=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id"), index=True)
    firmware_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("firmware_versions.id"), index=True
    )
    device_uid: Mapped[str] = mapped_column(String(24), index=True)
    can_interface: Mapped[str] = mapped_column(String(40))
    can_channel: Mapped[str] = mapped_column(String(80))
    can_bitrate: Mapped[int] = mapped_column(Integer)
    hardware_info: Mapped[dict] = mapped_column(JSON, default=dict)
    source_mode: Mapped[str] = mapped_column(String(255))
    target_mode: Mapped[str | None] = mapped_column(String(255))
    app_version_before: Mapped[int | None] = mapped_column(Integer)
    app_version_after: Mapped[int | None] = mapped_column(Integer)
    firmware_version_label: Mapped[str | None] = mapped_column(String(120))
    firmware_app_version_code: Mapped[int | None] = mapped_column(Integer)
    firmware_file_name: Mapped[str] = mapped_column(String(260))
    firmware_file_format: Mapped[str] = mapped_column(String(8))
    firmware_file_size: Mapped[int] = mapped_column(Integer)
    firmware_sha256: Mapped[str] = mapped_column(String(64), index=True)
    firmware_crc32: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default="FLASHING", index=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at_beijing: Mapped[str] = mapped_column(String(32), default=beijing_now_text)
    completed_at_beijing: Mapped[str | None] = mapped_column(String(32))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"))
    action: Mapped[str] = mapped_column(String(80), index=True)
    object_type: Mapped[str | None] = mapped_column(String(50))
    object_id: Mapped[str | None] = mapped_column(String(80))
    result: Mapped[str] = mapped_column(String(20), default="SUCCESS")
    ip_address: Mapped[str | None] = mapped_column(String(45))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
