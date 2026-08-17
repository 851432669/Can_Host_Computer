"""超级管理员维护网页管理员账号所需结构。"""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class WebAdminAccountUpdate(BaseModel):
    """封装 WebAdminAccountUpdate 相关状态与操作。"""
    expected_revision: int = Field(ge=0)
    authorization_starts_at: datetime
    authorization_expires_at: datetime

    @model_validator(mode="after")
    def validate_range(self):
        """校验validate range相关数据或处理结果。"""
        if self.authorization_expires_at <= self.authorization_starts_at:
            raise ValueError("授权截止日期必须晚于开始日期")
        return self
