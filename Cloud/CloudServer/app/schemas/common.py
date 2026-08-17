"""多个接口共用的分页结构。"""

from typing import Generic, TypeVar

from pydantic import BaseModel


Item = TypeVar("Item")


class Page(BaseModel, Generic[Item]):
    """定义 Page 接口响应数据模型。"""
    items: list[Item]
    total: int
    page: int
    page_size: int

