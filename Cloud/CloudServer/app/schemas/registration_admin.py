"""网页管理员审批注册申请使用的数据结构。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RegistrationApplicationView(BaseModel):
    """定义 RegistrationApplicationView 接口响应数据模型。"""
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    username: str | None = None
    display_name: str | None = None
    machine_id: str
    machine_name: str
    status: str
    requested_at: datetime
    reviewed_at: datetime | None
    rejection_reason: str | None


class RegistrationDecision(BaseModel):
    """定义 RegistrationDecision 接口请求数据模型。"""
    decision: str = Field(pattern=r"^(APPROVE|REJECT)$")
    role: str | None = Field(default=None, pattern=r"^(USER|ADMIN)$")
    authorization_starts_at: datetime | None = None
    authorization_expires_at: datetime | None = None
    rejection_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_decision_fields(self):
        """校验validate decision fields相关数据或处理结果。"""
        if self.decision == "APPROVE":
            if not self.role or not self.authorization_starts_at or not self.authorization_expires_at:
                raise ValueError("批准申请必须设置角色及授权起止日期")
            if self.authorization_expires_at <= self.authorization_starts_at:
                raise ValueError("授权截止日期必须晚于开始日期")
        elif not self.rejection_reason:
            raise ValueError("拒绝申请必须填写原因")
        return self

