"""普通用户注册、登录、刷新令牌和读取个人信息。"""

from fastapi import APIRouter, Request, status

from app.api.dependencies import CurrentLoginSession, CurrentUser, DbSession
from app.schemas.auth import HeartbeatResponse, LoginRequest, RefreshRequest, TokenResponse
from app.schemas.users import UserView
from app.services.auth import AuthService
from app.core.time import utc_now


router = APIRouter(prefix="/auth", tags=["账号认证"])


def _client_ip(request: Request) -> str | None:
    """从请求中提取客户端来源 IP 地址。"""
    return request.client.host if request.client else None


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: DbSession):
    """处理login对应的业务流程。"""
    return AuthService(db).login(payload, _client_ip(request))


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: DbSession):
    """使用刷新令牌换取新的访问令牌。"""
    return AuthService(db).refresh(payload.refresh_token)


@router.get("/me", response_model=UserView)
def me(user: CurrentUser):
    """处理me对应的业务流程。"""
    return user


@router.post("/heartbeat", response_model=HeartbeatResponse)
def heartbeat(session: CurrentLoginSession, db: DbSession):
    """刷新在线状态，并同步最新授权期限和机器许可证。"""
    return AuthService(db).heartbeat(session)


@router.post("/logout", status_code=204)
def logout(session: CurrentLoginSession, db: DbSession):
    """只撤销当前电脑的登录会话。"""
    now = utc_now()
    session.revoked_at = now
    session.last_seen_at = now
    db.commit()
