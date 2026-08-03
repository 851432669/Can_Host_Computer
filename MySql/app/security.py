"""密码、令牌和设备密钥加密相关的基础函数。

密码使用 Argon2id；访问令牌使用短期 JWT，并由服务器端可撤销 LoginSession
支撑；设备 AES/HMAC 密钥使用服务器 KEK 和 AES-GCM 包装后再写入 MySQL。
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import settings


password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def validate_password(password: str) -> None:
    if not password:
        raise ValueError("password must not be empty")


def hash_password(password: str) -> str:
    """校验密码非空，并返回带随机盐的 Argon2id 哈希。"""
    validate_password(password)
    return password_hasher.hash(password)


def verification_code_hash(purpose: str, email: str, code: str) -> str:
    """保存前将一次性验证码与用途及规范化邮箱绑定。"""
    material = f"{purpose}:{email.lower()}:{code}:{settings.jwt_secret}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hasher.verify(encoded, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_public_id: str, session_id: str) -> tuple[str, datetime]:
    """签发通过会话 ID 引用可撤销数据库会话的 JWT。"""
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_access_minutes)
    token = jwt.encode(
        {"sub": user_public_id, "sid": session_id, "type": "access", "exp": expires},
        settings.jwt_secret,
        algorithm="HS256",
    )
    return token, expires


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])


def new_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hashlib.sha256(raw.encode("ascii")).hexdigest()


def refresh_token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _kek() -> bytes:
    try:
        key = base64.urlsafe_b64decode(settings.server_kek.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("SERVER_KEK is not valid URL-safe base64") from exc
    if len(key) != 32:
        raise RuntimeError("SERVER_KEK must decode to exactly 32 bytes")
    return key


def encrypt_device_secret(secret: bytes, device_uid: str) -> bytes:
    """包装一项设备密钥，并将 UID 作为 AES-GCM 关联数据参与认证。"""
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_kek()).encrypt(nonce, secret, device_uid.encode("ascii"))
    return nonce + ciphertext


def decrypt_device_secret(blob: bytes, device_uid: str) -> bytes:
    if len(blob) < 29:
        raise ValueError("encrypted device secret is invalid")
    return AESGCM(_kek()).decrypt(blob[:12], blob[12:], device_uid.encode("ascii"))
