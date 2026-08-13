"""多个接口共用的分页结构。"""

from typing import Generic, TypeVar

from pydantic import BaseModel


Item = TypeVar("Item")


class Page(BaseModel, Generic[Item]):
    items: list[Item]
    total: int
    page: int
    page_size: int

