"""在线注册、状态查询与登录前许可证领取结构。"""

from datetime import datetime

from pydantic import BaseModel, Field


class RegistrationApply(BaseModel):
    """定义 RegistrationApply 接口请求数据模型。"""
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    machine_id: str = Field(min_length=8, max_length=80)
    machine_name: str = Field(min_length=1, max_length=120)
    machine_public_key_pem: str = Field(min_length=80, max_length=500)


class RegistrationAccepted(BaseModel):
    """定义 RegistrationAccepted 接口响应数据模型。"""
    application_id: str
    claim_token: str
    status: str


class RegistrationStatusRequest(BaseModel):
    """定义 RegistrationStatusRequest 接口请求数据模型。"""
    claim_token: str = Field(min_length=20)
    machine_id: str = Field(min_length=8, max_length=80)


class RegistrationStatus(BaseModel):
    """定义 RegistrationStatus 接口响应数据模型。"""
    application_id: str
    status: str
    rejection_reason: str | None
    authorization_expires_at: datetime | None
    license_ready: bool


class LicenseClaim(RegistrationStatusRequest):
    """定义 LicenseClaim 接口请求数据模型。"""
    pass


class LicenseDownload(BaseModel):
    """定义 LicenseDownload 接口响应数据模型。"""
    file_name: str
    license_base64: str
    expires_at: datetime
    authorization_state: dict
