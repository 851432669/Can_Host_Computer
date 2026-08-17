"""网页管理员申请记录的数据库查询。"""

from sqlalchemy import func, select

from app.db.models.web_admin_application import (
    WebAdminPasswordResetApplication, WebAdminRegistrationApplication,
)


class WebAdminApplicationRepository:
    """封装 WebAdminApplication 数据的数据库访问操作。"""
    def __init__(self, db):
        """初始化 WebAdminApplicationRepository，保存依赖并建立默认状态。"""
        self.db = db

    def registration(self, public_id: str):
        """处理registration对应的业务流程。"""
        return self.db.scalar(select(WebAdminRegistrationApplication).where(
            WebAdminRegistrationApplication.public_id == public_id
        ))

    def registration_for_user(self, user_id: int):
        """处理registration for user对应的业务流程。"""
        return self.db.scalar(select(WebAdminRegistrationApplication).where(
            WebAdminRegistrationApplication.user_id == user_id
        ))

    def password_reset(self, public_id: str):
        """处理password reset对应的业务流程。"""
        return self.db.scalar(select(WebAdminPasswordResetApplication).where(
            WebAdminPasswordResetApplication.public_id == public_id
        ))

    def pending_password_reset_for_user(self, user_id: int):
        """查询并返回pending password reset for user相关数据或处理结果。"""
        return self.db.scalar(select(WebAdminPasswordResetApplication).where(
            WebAdminPasswordResetApplication.user_id == user_id,
            WebAdminPasswordResetApplication.status.in_(["PENDING_REVIEW", "APPROVED"]),
        ))

    def list_registrations(self, status: str | None, offset: int, limit: int):
        """查询并返回list registrations相关数据或处理结果。"""
        filters = [WebAdminRegistrationApplication.status == status] if status else []
        base = select(WebAdminRegistrationApplication).where(*filters)
        items = list(self.db.scalars(
            base.order_by(WebAdminRegistrationApplication.requested_at.desc())
            .offset(offset).limit(limit)
        ))
        total = self.db.scalar(select(func.count(WebAdminRegistrationApplication.id)).where(*filters))
        return items, int(total or 0)

    def list_password_resets(self, status: str | None, offset: int, limit: int):
        """查询并返回list password resets相关数据或处理结果。"""
        filters = [WebAdminPasswordResetApplication.status == status] if status else []
        base = select(WebAdminPasswordResetApplication).where(*filters)
        items = list(self.db.scalars(
            base.order_by(WebAdminPasswordResetApplication.requested_at.desc())
            .offset(offset).limit(limit)
        ))
        total = self.db.scalar(select(func.count(WebAdminPasswordResetApplication.id)).where(*filters))
        return items, int(total or 0)
