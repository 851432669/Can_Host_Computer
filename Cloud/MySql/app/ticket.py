"""固定 144 字节的服务器二进制授权票据格式。

固定小端布局便于后续通过经典 CAN 传输给 Boot。尾部 HMAC 使用目标设备密钥
认证全部头字段；本模块只负责构造和校验，不负责发送票据。
"""

from __future__ import annotations

import hashlib
import hmac
import struct
import uuid
from dataclasses import dataclass


TICKET_MAGIC = b"CANT"
TICKET_PROTOCOL_VERSION = 1
TICKET_HEADER_FORMAT = "<4sBBH16s12s32sIIB3x16sIIQ"
TICKET_HEADER_SIZE = struct.calcsize(TICKET_HEADER_FORMAT)
TICKET_SIZE = TICKET_HEADER_SIZE + 32


@dataclass(frozen=True)
class TicketFields:
    job_uuid: str
    device_uid: str
    firmware_sha256: str
    image_size: int
    firmware_version_code: int
    target_slot: str
    nonce: bytes
    issued_at: int
    expires_at: int
    upgrade_counter: int


def build_ticket(fields: TicketFields, device_hmac_key: bytes) -> bytes:
    """序列化已校验字段，并在尾部追加 HMAC-SHA256 认证值。"""
    uid = bytes.fromhex(fields.device_uid)
    digest = bytes.fromhex(fields.firmware_sha256)
    if len(uid) != 12:
        raise ValueError("STM32 UID must be 12 bytes / 24 hex characters")
    if len(digest) != 32 or len(fields.nonce) != 16:
        raise ValueError("firmware SHA256 or nonce length is invalid")
    if fields.target_slot not in ("A", "B"):
        raise ValueError("target slot must be A or B")
    header = struct.pack(
        TICKET_HEADER_FORMAT,
        TICKET_MAGIC,
        TICKET_PROTOCOL_VERSION,
        0,
        TICKET_HEADER_SIZE,
        uuid.UUID(fields.job_uuid).bytes,
        uid,
        digest,
        fields.image_size,
        fields.firmware_version_code,
        0 if fields.target_slot == "A" else 1,
        fields.nonce,
        fields.issued_at,
        fields.expires_at,
        fields.upgrade_counter,
    )
    return header + hmac.new(device_hmac_key, header, hashlib.sha256).digest()


def verify_ticket(ticket: bytes, device_hmac_key: bytes) -> bool:
    """使用恒定时间比较，避免泄露正确 HMAC 的前缀信息。"""
    return len(ticket) == TICKET_SIZE and hmac.compare_digest(
        ticket[-32:], hmac.new(device_hmac_key, ticket[:-32], hashlib.sha256).digest()
    )
