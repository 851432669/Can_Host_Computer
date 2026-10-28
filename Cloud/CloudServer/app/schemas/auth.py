"""认证接口输入输出。"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.users import UserView


class RegisterRequest(BaseModel):
    """定义 RegisterRequest 接口请求数据模型。"""
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    authorization_days: int = Field(default=365, ge=1, le=3650)


class LoginRequest(BaseModel):
    """定义 LoginRequest 接口请求数据模型。"""
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)
    machine_public_id: str | None = Field(default=None, max_length=80)
    account_license: bool = False


class RefreshRequest(BaseModel):
    """定义 RefreshRequest 接口请求数据模型。"""
    refresh_token: str = Field(min_length=20)


class TokenResponse(BaseModel):
    """定义 TokenResponse 接口响应数据模型。"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserView
    license_base64: str | None = None
    authorization_state: dict | None = None


class HeartbeatResponse(BaseModel):
    """在线上位机定期获取的账号授权与最新许可证快照。"""

    user: UserView
    license_base64: str | None = None
    authorization_state: dict | None = None
