"""管理员修改账号角色和授权期限。"""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class AccountAuthorizationUpdate(BaseModel):
    role: str = Field(pattern=r"^(USER|ADMIN)$")
    expected_revision: int = Field(ge=0)
    authorization_starts_at: datetime
    authorization_expires_at: datetime

    @model_validator(mode="after")
    def validate_range(self):
        if self.authorization_expires_at <= self.authorization_starts_at:
            raise ValueError("授权截止日期必须晚于开始日期")
        return self
