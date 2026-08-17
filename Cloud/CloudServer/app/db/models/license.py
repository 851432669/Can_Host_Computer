"""机器注册申请和服务器签发的离线许可证。"""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utc_now
from app.db.base import Base


class RegistrationApplication(Base):
    """定义 RegistrationApplication 数据库实体及字段关系。"""
    __tablename__ = "registration_applications"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    machine_id: Mapped[str] = mapped_column(String(80), index=True)
    machine_name: Mapped[str] = mapped_column(String(120))
    machine_public_key_pem: Mapped[str] = mapped_column(Text)
    claim_token_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), default="PENDING_REVIEW", index=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OfflineLicense(Base):
    """定义 OfflineLicense 数据库实体及字段关系。"""
    __tablename__ = "offline_licenses"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, index=True
    )
    application_id: Mapped[int] = mapped_column(
        ForeignKey("registration_applications.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    machine_id: Mapped[str] = mapped_column(String(80), index=True)
    license_version: Mapped[int] = mapped_column(Integer, default=1)
    encrypted_blob: Mapped[bytes] = mapped_column(LargeBinary(8192))
    payload_sha256: Mapped[str] = mapped_column(String(64), index=True)
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
