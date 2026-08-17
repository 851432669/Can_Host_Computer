"""创建首次启动必需的组织和管理员，重复执行不会产生重复数据。"""

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, normalize_username
from app.db.models.organization import Organization
from app.db.models.user import User
from app.db.session import get_session_factory
from app.services.roles import SUPER_ADMIN


def bootstrap_data() -> None:
    """初始化组织、超级管理员等系统基础数据。"""
    settings = get_settings()
    with get_session_factory()() as db:
        organization = db.scalar(select(Organization).where(Organization.name == "Default"))
        if organization is None:
            organization = Organization(name="Default")
            db.add(organization)
            db.flush()

        # 数据库中只要已有管理员就不再按 .env 重建，确保改名后重启不会
        # 意外创建第二个默认管理员。
        admin = db.scalar(select(User).where(
            User.username_normalized == normalize_username(
                settings.bootstrap_admin_username
            )
        ))
        if admin is None:
            normalized = normalize_username(settings.bootstrap_admin_username)
            db.add(
                User(
                    organization_id=organization.id,
                    username=settings.bootstrap_admin_username,
                    username_normalized=normalized,
                    display_name=settings.bootstrap_admin_display_name,
                    password_hash=hash_password(settings.bootstrap_admin_password),
                    role=SUPER_ADMIN,
                    status="ACTIVE",
                )
            )
        else:
            # 初始配置账号始终保持超级管理员身份，不能被普通管理接口降级。
            admin.role = SUPER_ADMIN
            admin.status = "ACTIVE"
            admin.deleted_at = None
            admin.deleted_by_user_id = None
        db.commit()


if __name__ == "__main__":
    bootstrap_data()
