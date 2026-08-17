"""授权申请审核接口模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AuthorizationView(BaseModel):
    """定义 AuthorizationView 接口响应数据模型。"""
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    username: str | None = None
    display_name: str | None = None
    request_type: str
    user_id: int
    status: str
    requested_at: datetime
    reviewed_at: datetime | None
    review_comment: str | None
    requested_expires_at: datetime | None
    payload_sha256: str | None
    signed_at: datetime | None


class ReviewRequest(BaseModel):
    """定义 ReviewRequest 接口请求数据模型。"""
    decision: str = Field(pattern=r"^(APPROVE|REJECT)$")
    comment: str | None = Field(default=None, max_length=1000)


class SigningKeyCreate(BaseModel):
    """定义 SigningKeyCreate 接口请求数据模型。"""
    name: str = Field(min_length=1, max_length=120)
    public_key_pem: str = Field(min_length=80, max_length=2000)


class SigningKeyView(BaseModel):
    """定义 SigningKeyView 接口响应数据模型。"""
    model_config = ConfigDict(from_attributes=True)

    key_id: str
    name: str
    algorithm: str
    fingerprint_sha256: str
    status: str
    created_at: datetime


class SigningPayloadView(BaseModel):
    """定义 SigningPayloadView 接口响应数据模型。"""
    request_id: str
    username: str
    request_type: str
    expires_at: datetime
    payload_base64: str
    payload_sha256: str


class SignatureSubmit(BaseModel):
    """封装 SignatureSubmit 相关状态与操作。"""
    key_id: str = Field(min_length=8, max_length=32)
    signature_base64: str = Field(min_length=80, max_length=120)


class AuthorizationResult(BaseModel):
    """定义 AuthorizationResult 接口响应数据模型。"""
    public_id: str
    request_id: str
    username: str
    key_id: str
    issued_at: datetime
    expires_at: datetime
    status: str
