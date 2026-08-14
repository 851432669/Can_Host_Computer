"""网页管理员注册和找回密码接口结构。"""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class WebAdminRegistrationApply(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class WebAdminPasswordResetApply(BaseModel):
    username: str = Field(min_length=1, max_length=80)


class WebAdminWorkflowAccepted(BaseModel):
    application_id: str
    claim_token: str
    status: str


class WebAdminWorkflowClaim(BaseModel):
    claim_token: str = Field(min_length=20)


class WebAdminPasswordResetComplete(WebAdminWorkflowClaim):
    new_password: str = Field(min_length=1, max_length=256)


class WebAdminWorkflowStatus(BaseModel):
    application_id: str
    status: str
    rejection_reason: str | None = None


class WebAdminDecision(BaseModel):
    decision: str = Field(pattern=r"^(APPROVE|REJECT)$")
    rejection_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_rejection(self):
        if self.decision == "REJECT" and not self.rejection_reason:
            raise ValueError("拒绝申请必须填写原因")
        return self


class WebAdminApplicationView(BaseModel):
    public_id: str
    username: str
    display_name: str
    status: str
    requested_at: datetime
    reviewed_at: datetime | None
    rejection_reason: str | None
