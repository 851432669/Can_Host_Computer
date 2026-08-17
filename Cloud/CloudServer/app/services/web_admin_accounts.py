"""网页管理员账号授权管理，与上位机账号授权完全隔离。"""

from sqlalchemy import func, select

from app.core.time import ensure_utc, utc_now
from app.db.models.session import LoginSession
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.schemas.common import Page
from app.schemas.users import UserView
from app.services.errors import BusinessError
from app.services.roles import WEB_ADMIN


class WebAdminAccountService:
    """集中实现 WebAdminAccount 相关业务规则与流程。"""
    def __init__(self, db):
        """初始化 WebAdminAccountService，保存依赖并建立默认状态。"""
        self.db = db
        self.audit = AuditRepository(db)

    def _account(self, public_id: str) -> User:
        """执行account内部辅助逻辑。"""
        user = self.db.scalar(select(User).where(
            User.public_id == public_id, User.role == WEB_ADMIN
        ))
        if not user:
            raise BusinessError("网页管理员账号不存在", code="WEB_ADMIN_NOT_FOUND", status_code=404)
        return user

    def list(self, username: str | None, status: str | None, page: int, page_size: int):
        """查询并返回list相关数据或处理结果。"""
        filters = [User.role == WEB_ADMIN, User.deleted_at.is_(None)]
        if username:
            filters.append(User.username_normalized.contains(username.strip().casefold()))
        if status:
            filters.append(User.status == status)
        total = int(self.db.scalar(select(func.count(User.id)).where(*filters)) or 0)
        items = self.db.scalars(select(User).where(*filters).order_by(
            User.id.desc()
        ).offset((page - 1) * page_size).limit(page_size))
        return Page[UserView](
            items=[UserView.model_validate(item) for item in items], total=total,
            page=page, page_size=page_size,
        )

    def save(self, public_id: str, payload, actor: User) -> User:
        """创建或保存save相关数据或处理结果。"""
        user = self._account(public_id)
        updated = UserRepository(self.db).update_authorization_if_revision(
            user_id=user.id, expected_revision=payload.expected_revision,
            role=WEB_ADMIN, status="ACTIVE",
            starts_at=ensure_utc(payload.authorization_starts_at),
            expires_at=ensure_utc(payload.authorization_expires_at),
        )
        if not updated:
            self.db.rollback()
            raise BusinessError(
                "账号信息已被其他管理员修改，请刷新后重试",
                code="ACCOUNT_VERSION_CONFLICT", status_code=409,
            )
        self.db.expire(user)
        self.db.refresh(user)
        self.audit.add(
            action="WEB_ADMIN_AUTHORIZATION_UPDATED", actor_user_id=actor.id,
            object_type="USER", object_id=user.public_id,
        )
        self.db.commit()
        return user

    def revoke(self, public_id: str, actor: User) -> User:
        """中止账号授权并使后续在线登录失效。"""
        user = self._account(public_id)
        now = utc_now()
        user.status = "DISABLED"
        user.authorization_revision += 1
        for session in self.db.scalars(select(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None)
        )):
            session.revoked_at = now
            session.last_seen_at = now
        self.audit.add(
            action="WEB_ADMIN_AUTHORIZATION_REVOKED", actor_user_id=actor.id,
            object_type="USER", object_id=user.public_id,
        )
        self.db.commit()
        return user

    def soft_delete(self, public_id: str, actor: User) -> User:
        """逻辑注销网页管理员，保留审计和历史工单回复关系。"""
        user = self._account(public_id)
        now = utc_now()
        for session in self.db.scalars(select(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None)
        )):
            session.revoked_at = now
            session.last_seen_at = now
        user.status = "DELETED"
        user.deleted_at = now
        user.deleted_by_user_id = actor.id
        user.authorization_revision += 1
        self.audit.add(
            action="WEB_ADMIN_SOFT_DELETED", actor_user_id=actor.id,
            object_type="USER", object_id=user.public_id,
        )
        self.db.commit()
        return user
