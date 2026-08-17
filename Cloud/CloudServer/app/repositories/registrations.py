"""注册申请和离线许可证的数据访问。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.license import OfflineLicense, RegistrationApplication


class RegistrationRepository:
    """封装 Registration 数据的数据库访问操作。"""
    def __init__(self, db: Session):
        """初始化 RegistrationRepository，保存依赖并建立默认状态。"""
        self.db = db

    def add_application(self, application: RegistrationApplication):
        """创建或保存add application相关数据或处理结果。"""
        self.db.add(application)
        self.db.flush()
        return application

    def by_public_id(self, public_id: str):
        """处理by public id对应的业务流程。"""
        return self.db.scalar(
            select(RegistrationApplication).where(
                RegistrationApplication.public_id == public_id
            )
        )

    def by_user_id(self, user_id: int):
        """返回账号当前的机器注册申请；拒绝后重新申请会复用并重置该记录。"""
        return self.db.scalar(
            select(RegistrationApplication).where(
                RegistrationApplication.user_id == user_id
            )
        )

    def list_applications(
        self, status: str | None, offset: int, limit: int
    ) -> tuple[list[RegistrationApplication], int]:
        """查询并返回list applications相关数据或处理结果。"""
        filters = [RegistrationApplication.status == status] if status else []
        statement = (
            select(RegistrationApplication)
            .where(*filters)
            .order_by(RegistrationApplication.requested_at.desc())
            .offset(offset)
            .limit(limit)
        )
        count = select(func.count(RegistrationApplication.id)).where(*filters)
        return list(self.db.scalars(statement)), int(self.db.scalar(count) or 0)

    def active_license(self, user_id: int, machine_id: str):
        """处理active license对应的业务流程。"""
        return self.db.scalar(
            select(OfflineLicense)
            .where(
                OfflineLicense.user_id == user_id,
                OfflineLicense.machine_id == machine_id,
                OfflineLicense.status == "ACTIVE",
            )
            .order_by(OfflineLicense.license_version.desc())
        )

    def add_license(self, license_record: OfflineLicense):
        """创建或保存add license相关数据或处理结果。"""
        self.db.add(license_record)
        self.db.flush()
        return license_record
