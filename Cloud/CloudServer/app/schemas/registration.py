"""在线注册、状态查询与登录前许可证领取结构。"""

from datetime import datetime

from pydantic import BaseModel, Field


class RegistrationApply(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    machine_id: str = Field(min_length=8, max_length=80)
    machine_name: str = Field(min_length=1, max_length=120)
    machine_public_key_pem: str = Field(min_length=80, max_length=500)


class RegistrationAccepted(BaseModel):
    application_id: str
    claim_token: str
    status: str


class RegistrationStatusRequest(BaseModel):
    claim_token: str = Field(min_length=20)
    machine_id: str = Field(min_length=8, max_length=80)


class RegistrationStatus(BaseModel):
    application_id: str
    status: str
    rejection_reason: str | None
    authorization_expires_at: datetime | None
    license_ready: bool


class LicenseClaim(RegistrationStatusRequest):
    pass


class LicenseDownload(BaseModel):
    file_name: str
    license_base64: str
    expires_at: datetime
