"""密码摘要、JWT 和刷新令牌相关的纯安全函数。"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings
from app.core.time import utc_now


_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def normalize_username(username: str) -> str:
    """账号查重统一忽略两侧空格和英文大小写。"""
    return username.strip().casefold()


def hash_password(password: str) -> str:
    """使用安全算法生成密码哈希，避免保存明文密码。"""
    if not password:
        raise ValueError("密码不能为空")
    return _password_hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    """校验输入密码是否与已保存的密码哈希匹配。"""
    try:
        return _password_hasher.verify(encoded, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_refresh_token() -> tuple[str, str]:
    """数据库只保存刷新令牌摘要，原文只返回给客户端一次。"""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    """计算刷新令牌摘要，数据库仅保存不可逆结果。"""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_access_token(user_id: str, session_id: str) -> tuple[str, object]:
    """生成带用户、会话和到期时间的访问令牌。"""
    settings = get_settings()
    expires_at = utc_now() + timedelta(minutes=settings.jwt_access_minutes)
    token = jwt.encode(
        {"sub": user_id, "sid": session_id, "type": "access", "exp": expires_at},
        settings.jwt_secret,
        algorithm="HS256",
    )
    return token, expires_at


def decode_access_token(token: str) -> dict:
    """校验并解析访问令牌中的身份声明。"""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])

