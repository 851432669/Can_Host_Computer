"""API 与管理命令行工具共用的 SQLAlchemy 引擎和会话生命周期。"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=1800)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """为每个请求提供独立会话，并确保请求结束后释放数据库连接。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
