"""所有 ORM 模型共用的声明基类。"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """封装 Base 相关状态与操作。"""
    pass

