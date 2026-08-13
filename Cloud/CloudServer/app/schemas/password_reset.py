"""密码重置申请、审核和完成阶段的输入输出结构。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PasswordResetApply(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    machine_id: str = Field(min_length=8, max_length=80)


class PasswordResetAccepted(BaseModel):
    application_id: str
    claim_token: str
    status: str


class PasswordResetStatusRequest(BaseModel):
    claim_token: str = Field(min_length=20)
    machine_id: str = Field(min_length=8, max_length=80)


class PasswordResetComplete(PasswordResetStatusRequest):
    new_password: str = Field(min_length=1, max_length=256)


class PasswordResetStatus(BaseModel):
    application_id: str
    status: str
    rejection_reason: str | None
    license_base64: str | None = None
    license_expires_at: datetime | None = None


class PasswordResetView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    public_id: str
    username: str | None = None
    machine_id: str
    status: str
    requested_at: datetime
    reviewed_at: datetime | None
    rejection_reason: str | None


class PasswordResetDecision(BaseModel):
    decision: str = Field(pattern=r"^(APPROVE|REJECT)$")
    rejection_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.decision == "REJECT" and not self.rejection_reason:
            raise ValueError("拒绝密码重置必须填写原因")
        return self
