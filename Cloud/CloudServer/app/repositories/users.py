"""账号相关数据库查询。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.models.license import RegistrationApplication


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_normalized_username(self, username: str) -> User | None:
        return self.db.scalar(
            select(User).where(User.username_normalized == username)
        )

    def by_public_id(self, public_id: str) -> User | None:
        return self.db.scalar(select(User).where(User.public_id == public_id))

    def list_all(self, *, offset: int, limit: int) -> list[User]:
        statement = select(User).order_by(User.id.desc()).offset(offset).limit(limit)
        return list(self.db.scalars(statement))

    def count_all(self) -> int:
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
        statement = (
            select(func.count(User.id))
            .join(RegistrationApplication, RegistrationApplication.user_id == User.id)
        )
        return int(self.db.scalar(statement) or 0)

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user
