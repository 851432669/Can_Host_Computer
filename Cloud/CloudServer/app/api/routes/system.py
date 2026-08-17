"""健康检查不依赖认证，供 Docker 和负载均衡器使用。"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db


router = APIRouter(tags=["系统"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """返回 API 与数据库的健康状态。"""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}

