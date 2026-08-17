"""密码重置申请的数据库查询。"""

from sqlalchemy import func, select

from app.db.models.password_reset import PasswordResetApplication


class PasswordResetRepository:
    """封装 PasswordReset 数据的数据库访问操作。"""
    def __init__(self, db):
        """初始化 PasswordResetRepository，保存依赖并建立默认状态。"""
        self.db = db

    def add(self, item):
        """创建或保存add相关数据或处理结果。"""
        self.db.add(item)
        self.db.flush()
        return item

    def by_public_id(self, public_id: str):
        """处理by public id对应的业务流程。"""
        return self.db.scalar(select(PasswordResetApplication).where(
            PasswordResetApplication.public_id == public_id
        ))

    def pending_for_user(self, user_id: int):
        """查询并返回pending for user相关数据或处理结果。"""
        return self.db.scalar(select(PasswordResetApplication).where(
            PasswordResetApplication.user_id == user_id,
            PasswordResetApplication.status.in_(["PENDING_REVIEW", "APPROVED"]),
        ).order_by(PasswordResetApplication.id.desc()))

    def list(self, status: str | None, offset: int, limit: int):
        """查询并返回list相关数据或处理结果。"""
        filters = [PasswordResetApplication.status == status] if status else []
        query = select(PasswordResetApplication).where(*filters).order_by(
            PasswordResetApplication.requested_at.desc()
        ).offset(offset).limit(limit)
        count = select(func.count(PasswordResetApplication.id)).where(*filters)
        return list(self.db.scalars(query)), int(self.db.scalar(count) or 0)
