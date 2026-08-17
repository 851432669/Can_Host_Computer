"""账号相关数据库查询。"""

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.models.license import RegistrationApplication


class UserRepository:
    """封装 User 数据的数据库访问操作。"""
    def __init__(self, db: Session):
        """初始化 UserRepository，保存依赖并建立默认状态。"""
        self.db = db

    def by_normalized_username(self, username: str) -> User | None:
        """处理by normalized username对应的业务流程。"""
        return self.db.scalar(
            select(User).where(User.username_normalized == username)
        )

    def by_public_id(self, public_id: str) -> User | None:
        """处理by public id对应的业务流程。"""
        return self.db.scalar(select(User).where(User.public_id == public_id))

    def list_all(self, *, offset: int, limit: int) -> list[User]:
        """查询并返回list all相关数据或处理结果。"""
        statement = select(User).order_by(User.id.desc()).offset(offset).limit(limit)
        return list(self.db.scalars(statement))

    def count_all(self) -> int:
        """处理count all对应的业务流程。"""
        return int(self.db.scalar(select(func.count(User.id))) or 0)

    def list_registered(self, *, offset: int, limit: int) -> list[User]:
        """只列出从上位机提交过机器注册申请的业务账号。"""
        statement = (
            select(User)
            .join(RegistrationApplication, RegistrationApplication.user_id == User.id)
            .order_by(User.id.desc())
            .offset(offset).limit(limit)
        )
        return list(self.db.scalars(statement))

    def count_registered(self) -> int:
        """处理count registered对应的业务流程。"""
        statement = (
            select(func.count(User.id))
            .join(RegistrationApplication, RegistrationApplication.user_id == User.id)
        )
        return int(self.db.scalar(statement) or 0)

    def search_registered(
        self, *, username: str | None, status: str | None,
        include_deleted: bool, offset: int, limit: int,
    ) -> tuple[list[User], int]:
        """分页搜索可管理账号；待审核和审核拒绝记录不属于正式账号列表。"""
        filters = [User.status.notin_(("PENDING_REVIEW", "REJECTED"))]
        if username:
            filters.append(
                User.username_normalized.contains(username.strip().casefold())
            )
        if status:
            filters.append(User.status == status.upper())
        if not include_deleted:
            filters.append(User.status != "DELETED")
        base = select(User).join(
            RegistrationApplication,
            RegistrationApplication.user_id == User.id,
        ).where(*filters)
        items = list(self.db.scalars(
            base.order_by(User.id.desc()).offset(offset).limit(limit)
        ))
        count = self.db.scalar(
            select(func.count(User.id)).join(
                RegistrationApplication,
                RegistrationApplication.user_id == User.id,
            ).where(*filters)
        )
        return items, int(count or 0)

    def add(self, user: User) -> User:
        """创建或保存add相关数据或处理结果。"""
        self.db.add(user)
        self.db.flush()
        return user

    def update_authorization_if_revision(
        self, *, user_id: int, expected_revision: int, role: str, status: str,
        starts_at: datetime, expires_at: datetime,
    ) -> bool:
        """仅当修订号未变化时原子更新授权，防止并发管理员互相覆盖。"""
        result = self.db.execute(
            update(User)
            .where(
                User.id == user_id,
                User.authorization_revision == expected_revision,
            )
            .values(
                role=role,
                status=status,
                authorization_starts_at=starts_at,
                authorization_expires_at=expires_at,
                authorization_revision=User.authorization_revision + 1,
            )
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1
