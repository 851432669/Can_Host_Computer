"""FastAPI 使用的身份认证与角色权限依赖。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import LoginSession, User
from .security import decode_access_token


bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    """校验 JWT、服务器会话状态以及当前账号状态。"""
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid access token") from exc
    session = db.get(LoginSession, payload.get("sid"))
    user = db.scalar(select(User).where(User.public_id == payload.get("sub")))
    now = datetime.now(timezone.utc)
    if (session is None or user is None or session.revoked_at is not None or user.status != "ACTIVE"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session is not active")
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session expired")
    return user


def require_permission(permission: str):
    """构造权限依赖，支持通配权限或明确授予的单项权限。"""
    def dependency(user: User = Depends(current_user)) -> User:
        for link in user.roles:
            permissions = link.role.permissions or {}
            if permissions.get("*") or permissions.get(permission):
                return user
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"missing permission: {permission}")
    return dependency
