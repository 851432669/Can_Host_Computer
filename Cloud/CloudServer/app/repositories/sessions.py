"""登录会话数据库查询。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.session import LoginSession
from app.services.presence import session_is_online


class SessionRepository:
    """封装 Session 数据的数据库访问操作。"""
    def __init__(self, db: Session):
        """初始化 SessionRepository，保存依赖并建立默认状态。"""
        self.db = db

    def by_id(self, session_id: str) -> LoginSession | None:
        """处理by id对应的业务流程。"""
        return self.db.get(LoginSession, session_id)

    def by_refresh_hash(self, token_hash: str) -> LoginSession | None:
        """处理by refresh hash对应的业务流程。"""
        return self.db.scalar(
            select(LoginSession).where(LoginSession.refresh_token_hash == token_hash)
        )

    def add(self, login_session: LoginSession) -> LoginSession:
        """创建或保存add相关数据或处理结果。"""
        self.db.add(login_session)
        self.db.flush()
        return login_session

    def user_is_online(self, user_id: int) -> bool:
        """根据有效会话判断账号当前在线状态。"""
        sessions = self.db.scalars(
            select(LoginSession).where(LoginSession.user_id == user_id)
        )
        return any(
            session_is_online(item.last_seen_at, item.revoked_at) for item in sessions
        )

    def active_for_user(self, user_id: int) -> list[LoginSession]:
        """处理active for user对应的业务流程。"""
        return list(self.db.scalars(select(LoginSession).where(
            LoginSession.user_id == user_id,
            LoginSession.revoked_at.is_(None),
        )))

    def latest_active(self, user_id: int) -> LoginSession | None:
        """处理latest active对应的业务流程。"""
        return self.db.scalar(select(LoginSession).where(
            LoginSession.user_id == user_id,
            LoginSession.revoked_at.is_(None),
        ).order_by(LoginSession.created_at.desc()))
