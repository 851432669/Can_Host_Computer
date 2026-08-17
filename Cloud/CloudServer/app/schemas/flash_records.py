"""上位机烧录结果上传和管理端查询模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FlashRecordCreate(BaseModel):
    """定义 FlashRecordCreate 接口请求数据模型。"""
    event_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    machine_public_id: str | None = Field(default=None, max_length=80)
    device_uid: str = Field(pattern=r"^[0-9a-fA-F]{24}$")
    can_adapter: str = Field(min_length=1, max_length=80)
    can_channel: str = Field(min_length=1, max_length=40)
    can_bitrate: int = Field(gt=0, le=1_000_000)
    hardware_info: dict[str, object] = Field(default_factory=dict)
    source_slot: str | None = Field(default=None, pattern=r"^[AB]$")
    target_slot: str | None = Field(default=None, pattern=r"^[AB]$")
    app_version_before: str | None = Field(default=None, max_length=40)
    app_version_after: str | None = Field(default=None, max_length=40)
    firmware_file_name: str = Field(min_length=1, max_length=260)
    firmware_file_format: str = Field(pattern=r"^(BIN|HEX|IHX)$")
    firmware_file_size: int = Field(gt=0, le=0xB000)
    firmware_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    key_id: str | None = Field(default=None, max_length=80)
    status: str = Field(pattern=r"^(SUCCEEDED|FAILED|INTERRUPTED)$")
    duration_seconds: float = Field(ge=-1)
    error_command: str | None = Field(default=None, max_length=40)
    error_message: str | None = Field(default=None, max_length=2000)
    started_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_result(self):
        """失败耗时统一为 -1，成功记录必须有非负耗时。"""
        if self.status == "SUCCEEDED" and self.duration_seconds < 0:
            raise ValueError("成功记录的烧录耗时不能为负数")
        if self.status != "SUCCEEDED" and self.duration_seconds != -1:
            raise ValueError("失败或中断记录的烧录耗时必须为 -1")
        return self


class FlashRecordView(BaseModel):
    """定义 FlashRecordView 接口响应数据模型。"""
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    event_id: str
    operator_username: str
    machine_public_id: str | None
    device_uid: str
    can_adapter: str
    can_channel: str
    can_bitrate: int
    hardware_info: dict
    source_slot: str | None
    target_slot: str | None
    app_version_before: str | None
    app_version_after: str | None
    firmware_file_name: str
    firmware_file_format: str
    firmware_file_size: int
    firmware_sha256: str
    key_id: str | None
    status: str
    duration_seconds: float
    error_command: str | None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None
    received_at: datetime

