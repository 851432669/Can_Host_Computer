"""网页管理员注册和找回密码接口结构。"""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class WebAdminRegistrationApply(BaseModel):
    """定义 WebAdminRegistrationApply 接口请求数据模型。"""
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class WebAdminPasswordResetApply(BaseModel):
    """定义 WebAdminPasswordResetApply 接口请求数据模型。"""
    username: str = Field(min_length=1, max_length=80)


class WebAdminWorkflowAccepted(BaseModel):
    """定义 WebAdminWorkflowAccepted 接口响应数据模型。"""
    application_id: str
    claim_token: str
    status: str


class WebAdminWorkflowClaim(BaseModel):
    """定义 WebAdminWorkflowClaim 接口请求数据模型。"""
    claim_token: str = Field(min_length=20)


class WebAdminPasswordResetComplete(WebAdminWorkflowClaim):
    """封装 WebAdminPasswordResetComplete 相关状态与操作。"""
    new_password: str = Field(min_length=1, max_length=256)


class WebAdminWorkflowStatus(BaseModel):
    """定义 WebAdminWorkflowStatus 接口响应数据模型。"""
    application_id: str
    status: str
    rejection_reason: str | None = None


class WebAdminDecision(BaseModel):
    """定义 WebAdminDecision 接口请求数据模型。"""
    decision: str = Field(pattern=r"^(APPROVE|REJECT)$")
    rejection_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_rejection(self):
        """校验validate rejection相关数据或处理结果。"""
        if self.decision == "REJECT" and not self.rejection_reason:
            raise ValueError("拒绝申请必须填写原因")
        return self


class WebAdminApplicationView(BaseModel):
    """定义 WebAdminApplicationView 接口响应数据模型。"""
    public_id: str
    username: str
    display_name: str
    status: str
    requested_at: datetime
    reviewed_at: datetime | None
    rejection_reason: str | None
