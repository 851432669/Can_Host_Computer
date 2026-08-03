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
    validate_password(password)
    return password_hasher.hash(password)


def verification_code_hash(purpose: str, email: str, code: str) -> str:
    material = f"{purpose}:{email.lower()}:{code}:{settings.jwt_secret}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hasher.verify(encoded, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_public_id: str, session_id: str) -> tuple[str, datetime]:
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
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_kek()).encrypt(nonce, secret, device_uid.encode("ascii"))
    return nonce + ciphertext


def decrypt_device_secret(blob: bytes, device_uid: str) -> bytes:
    if len(blob) < 29:
        raise ValueError("encrypted device secret is invalid")
    return AESGCM(_kek()).decrypt(blob[:12], blob[12:], device_uid.encode("ascii"))
