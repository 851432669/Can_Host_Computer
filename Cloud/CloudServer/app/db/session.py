"""集中创建 SQLAlchemy 引擎和请求级数据库会话。"""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine():
    """查询并返回get engine相关数据或处理结果。"""
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
    )


@lru_cache
def get_session_factory():
    """查询并返回get session factory相关数据或处理结果。"""
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """每个 HTTP 请求独享一个会话，请求结束必定关闭。"""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()

