"""一次 CAN 固件烧录的不可变业务快照。"""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utc_now
from app.db.base import Base


class FlashRecord(Base):
    """定义 FlashRecord 数据库实体及字段关系。"""
    __tablename__ = "flash_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    public_id: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, index=True
    )
    operator_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    operator_username: Mapped[str] = mapped_column(String(80), index=True)
    machine_public_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    device_uid: Mapped[str] = mapped_column(String(24), index=True)
    can_adapter: Mapped[str] = mapped_column(String(80))
    can_channel: Mapped[str] = mapped_column(String(40))
    can_bitrate: Mapped[int] = mapped_column(Integer)
    hardware_info: Mapped[dict] = mapped_column(JSON, default=dict)
    source_slot: Mapped[str | None] = mapped_column(String(1), nullable=True)
    target_slot: Mapped[str | None] = mapped_column(String(1), nullable=True)
    app_version_before: Mapped[str | None] = mapped_column(String(40), nullable=True)
    app_version_after: Mapped[str | None] = mapped_column(String(40), nullable=True)
    firmware_file_name: Mapped[str] = mapped_column(String(260))
    firmware_file_format: Mapped[str] = mapped_column(String(8))
    firmware_file_size: Mapped[int] = mapped_column(Integer)
    firmware_sha256: Mapped[str] = mapped_column(String(64), index=True)
    key_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    duration_seconds: Mapped[float] = mapped_column(default=-1.0)
    error_command: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

