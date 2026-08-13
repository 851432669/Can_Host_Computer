"""HTTP API 使用的 Pydantic 请求和响应数据结构。

在数据进入接口逻辑或 MySQL 前拦截格式错误的值；ORMModel 允许直接序列化
SQLAlchemy 模型实例。
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    username: str
    password: str
    machine_public_id: str | None = None


class AuthCodeRequest(BaseModel):
    purpose: str = Field(pattern=r"^(REGISTER|RESET)$")
    email: str = Field(min_length=5, max_length=190,
                       pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    username: str = Field(min_length=3, max_length=80)


class AuthCodeResponse(BaseModel):
    message: str
    expires_in: int = 600
    development_code: str | None = None


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32,
                          pattern=r"^[A-Za-z0-9_]+$")
    email: str = Field(min_length=5, max_length=190,
                       pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1)
    verification_code: str = Field(pattern=r"^[0-9]{6}$")


class ResetPasswordRequest(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    email: str = Field(min_length=5, max_length=190,
                       pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    new_password: str = Field(min_length=1)
    verification_code: str = Field(pattern=r"^[0-9]{6}$")


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime


class RefreshRequest(BaseModel):
    refresh_token: str


class UserSummary(ORMModel):
    public_id: str
    username: str
    display_name: str
    status: str


class DeviceCreate(BaseModel):
    organization_id: int
    product_id: int
    device_uid: str = Field(pattern=r"^[0-9a-fA-F]{24}$")
    serial_number: str | None = None
    hardware_revision: str = "1.0"
    aes_key_hex: str = Field(pattern=r"^[0-9a-fA-F]{32}$")
    hmac_key_hex: str = Field(pattern=r"^[0-9a-fA-F]{64}$")


class DeviceSummary(ORMModel):
    public_id: str
    product_id: int
    device_uid: str
    serial_number: str | None
    active_slot: str
    upgrade_counter: int
    status: str


class MachineCreate(BaseModel):
    machine_name: str = Field(min_length=1, max_length=120)
    os_info: str | None = Field(default=None, max_length=255)
    certificate_public_key: str | None = None


class MachineSummary(ORMModel):
    public_id: str
    machine_name: str
    os_info: str | None
    status: str


class FirmwareCreate(BaseModel):
    product_id: int
    version_name: str
    version_code: int = Field(ge=1)
    release_channel: str = "STABLE"
    release_notes: str | None = None


class FirmwareSummary(ORMModel):
    public_id: str
    product_id: int
    version_name: str
    version_code: int
    release_channel: str
    status: str


class ArtifactCreate(BaseModel):
    slot: str = Field(pattern=r"^[AB]$")
    file_format: str = Field(pattern=r"^(BIN|HEX)$")
    storage_path: str
    file_size: int = Field(ge=8, le=0xB000)
    linked_address: int
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    crc32: int = Field(ge=0, le=0xFFFFFFFF)
    vector_stack: int
    vector_reset: int


class UpgradeAuthorizeRequest(BaseModel):
    device_uid: str = Field(pattern=r"^[0-9a-fA-F]{24}$")
    firmware_public_id: str
    machine_public_id: str | None = None


class UpgradeAuthorization(BaseModel):
    job_uuid: str
    target_slot: str
    nonce_hex: str
    upgrade_counter: int
    ticket_base64: str
    artifact_path: str
    artifact_sha256: str


class ProgressRequest(BaseModel):
    packet_number: int = Field(ge=0)
    written_bytes: int = Field(ge=0)


class CompleteRequest(BaseModel):
    ciphertext_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    active_slot: str = Field(pattern=r"^[AB]$")


class FailRequest(BaseModel):
    error_code: str
    error_message: str


class FlashRecordCreate(BaseModel):
    """CAN 烧写开始前采集的硬件和固件快照。"""
    device_uid: str = Field(pattern=r"^[0-9a-fA-F]{24}$")
    can_interface: str = Field(min_length=1, max_length=40)
    can_channel: str = Field(min_length=1, max_length=80)
    can_bitrate: int = Field(gt=0)
    hardware_info: dict[str, object]
    source_mode: str = Field(min_length=1, max_length=255)
    app_version_before: int | None = Field(default=None, ge=0)
    firmware_public_id: str | None = None
    firmware_version_label: str | None = Field(default=None, max_length=120)
    firmware_app_version_code: int | None = Field(default=None, ge=0)
    firmware_file_name: str = Field(min_length=1, max_length=260)
    firmware_file_format: str = Field(pattern=r"^(BIN|HEX|IHX)$")
    firmware_file_size: int = Field(ge=8, le=0xB000)
    firmware_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    firmware_crc32: int = Field(ge=0, le=0xFFFFFFFF)


class FlashRecordFinish(BaseModel):
    """烧写完成或捕获异常后上报的最终状态。"""
    status: str = Field(pattern=r"^(SUCCEEDED|FAILED)$")
    target_mode: str | None = Field(default=None, max_length=255)
    active_slot: str | None = Field(default=None, pattern=r"^[AB]$")
    app_version_after: int | None = Field(default=None, ge=0)
    error_message: str | None = None


class FlashRecordSummary(ORMModel):
    public_id: str
    operator_username: str | None
    device_uid: str
    can_interface: str
    can_channel: str
    can_bitrate: int
    hardware_info: dict[str, object]
    source_mode: str
    target_mode: str | None
    app_version_before: int | None
    app_version_after: int | None
    firmware_version_label: str | None
    firmware_app_version_code: int | None
    firmware_file_name: str
    firmware_file_format: str
    firmware_file_size: int
    firmware_sha256: str
    firmware_crc32: int
    status: str
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None
    started_at_beijing: str
    completed_at_beijing: str | None
