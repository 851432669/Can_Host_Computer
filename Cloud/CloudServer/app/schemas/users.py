"""账号对外数据结构，永远不暴露密码摘要和数据库主键。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field

from app.core.time import ensure_utc


class UserView(BaseModel):
    """定义 UserView 接口响应数据模型。"""
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    username: str
    display_name: str
    role: str
    status: str
    authorization_expires_at: datetime | None
    authorization_starts_at: datetime | None
    authorization_revision: int = 0
    online_status: str = "OFFLINE"
    last_login_at: datetime | None
    created_at: datetime
    deleted_at: datetime | None = None
    deleted_by_user_id: int | None = None

    @computed_field
    @property
    def authorization_duration_days(self) -> float | None:
        """授权天数由起止时间派生，数据库不重复保存第二份事实。"""
        if not self.authorization_starts_at or not self.authorization_expires_at:
            return None
        seconds = (
            ensure_utc(self.authorization_expires_at)
            - ensure_utc(self.authorization_starts_at)
        ).total_seconds()
        return round(max(0.0, seconds / 86400.0), 3)
