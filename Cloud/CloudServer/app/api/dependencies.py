"""认证和权限依赖，只负责把 HTTP 凭据转换为领域对象。"""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.core.time import ensure_utc, utc_now
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.db.session import get_db
from app.repositories.sessions import SessionRepository
from app.repositories.users import UserRepository
from app.services.roles import is_super_admin, is_web_admin


DbSession = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


def current_user(
    db: DbSession,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    """解析访问令牌并返回当前登录用户。"""
    if credentials is None:
        raise HTTPException(status_code=401, detail="缺少访问令牌")
    try:
        claims = decode_access_token(credentials.credentials)
        if claims.get("type") != "access":
            raise ValueError("token type")
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="访问令牌无效") from exc

    session = SessionRepository(db).by_id(str(claims.get("sid", "")))
    if not session or session.revoked_at or ensure_utc(session.expires_at) <= utc_now():
        raise HTTPException(status_code=401, detail="登录会话已失效")
    user = UserRepository(db).by_public_id(str(claims.get("sub", "")))
    if not user or user.status != "ACTIVE":
        raise HTTPException(status_code=403, detail="账号当前不可用")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def current_login_session(
    db: DbSession,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
):
    """解析当前访问令牌对应的精确会话，避免退出一台电脑时影响其他电脑。"""
    if credentials is None:
        raise HTTPException(status_code=401, detail="缺少访问令牌")
    try:
        claims = decode_access_token(credentials.credentials)
        if claims.get("type") != "access":
            raise ValueError("token type")
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="访问令牌无效") from exc
    session = SessionRepository(db).by_id(str(claims.get("sid", "")))
    if not session or session.revoked_at or ensure_utc(session.expires_at) <= utc_now():
        raise HTTPException(status_code=401, detail="登录会话已失效")
    return session


CurrentLoginSession = Annotated[LoginSession, Depends(current_login_session)]


def require_admin(user: CurrentUser) -> User:
    """校验当前用户是否具备管理权限。"""
    if not is_web_admin(user.role):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def require_super_admin(user: CurrentUser) -> User:
    """校验当前用户是否为超级管理员。"""
    if not is_super_admin(user.role):
        raise HTTPException(status_code=403, detail="需要超级管理员权限")
    return user


SuperAdminUser = Annotated[User, Depends(require_super_admin)]
