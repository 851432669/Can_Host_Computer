"""工单创建、回复和展示结构。"""

from datetime import datetime

from pydantic import BaseModel, Field


class TicketCreate(BaseModel):
    """定义 TicketCreate 接口请求数据模型。"""
    subject: str = Field(min_length=2, max_length=100)
    category: str = Field(pattern=r"^(TECHNICAL|OTHER)$")
    priority: str = Field(pattern=r"^(LOW|MEDIUM|HIGH)$")
    description: str = Field(min_length=10, max_length=200)


class TicketReplyCreate(BaseModel):
    """定义 TicketReplyCreate 接口请求数据模型。"""
    message: str = Field(min_length=1, max_length=2000)


class TicketReplyView(BaseModel):
    """定义 TicketReplyView 接口响应数据模型。"""
    public_id: str
    author_username: str
    is_admin: bool
    message: str
    created_at: datetime


class TicketView(BaseModel):
    """定义 TicketView 接口响应数据模型。"""
    public_id: str
    username: str
    subject: str
    category: str
    priority: str
    description: str
    status: str
    unread: bool
    created_at: datetime
    updated_at: datetime
    replies: list[TicketReplyView] = Field(default_factory=list)


class UnreadCount(BaseModel):
    """封装 UnreadCount 相关状态与操作。"""
    count: int
