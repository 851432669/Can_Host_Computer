"""普通用户注册、登录、刷新令牌和读取个人信息。"""

from fastapi import APIRouter, Request, status

from app.api.dependencies import CurrentLoginSession, CurrentUser, DbSession
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.schemas.users import UserView
from app.services.auth import AuthService
from app.core.time import utc_now


router = APIRouter(prefix="/auth", tags=["账号认证"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: DbSession):
    return AuthService(db).login(payload, _client_ip(request))


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: DbSession):
    return AuthService(db).refresh(payload.refresh_token)


@router.get("/me", response_model=UserView)
def me(user: CurrentUser):
    return user


@router.post("/heartbeat", status_code=204)
def heartbeat(session: CurrentLoginSession, db: DbSession):
    """只刷新当前Token绑定会话的最后在线时间。"""
    session.last_seen_at = utc_now()
    db.commit()


@router.post("/logout", status_code=204)
def logout(session: CurrentLoginSession, db: DbSession):
    """只撤销当前电脑的登录会话。"""
    now = utc_now()
    session.revoked_at = now
    session.last_seen_at = now
    db.commit()
