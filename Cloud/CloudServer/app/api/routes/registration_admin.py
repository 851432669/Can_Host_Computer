"""网页管理员查询和审批新注册申请。"""

from fastapi import APIRouter, Query

from app.api.dependencies import AdminUser, DbSession
from app.db.models.user import User
from app.repositories.registrations import RegistrationRepository
from app.schemas.common import Page
from app.schemas.registration_admin import (
    RegistrationApplicationView,
    RegistrationDecision,
)
from app.services.registration_admin import RegistrationAdminService


router = APIRouter(prefix="/admin/registrations", tags=["管理员-注册审批"])


@router.get("", response_model=Page[RegistrationApplicationView])
def list_registrations(
    _admin: AdminUser,
    db: DbSession,
    application_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """查询并返回list registrations相关数据或处理结果。"""
    items, total = RegistrationRepository(db).list_applications(
        application_status, (page - 1) * page_size, page_size
    )
    views = []
    for item in items:
        user = db.get(User, item.user_id)
        views.append(
            RegistrationApplicationView.model_validate(item).model_copy(
                update={"username": user.username, "display_name": user.display_name}
            )
        )
    return Page[RegistrationApplicationView](
        items=views, total=total, page=page, page_size=page_size
    )


@router.post("/{public_id}/decision", response_model=RegistrationApplicationView)
def decide_registration(
    public_id: str, payload: RegistrationDecision, admin: AdminUser, db: DbSession
):
    """更新decide registration相关数据或处理结果。"""
    application = RegistrationAdminService(db).decide(public_id, payload, admin)
    user = db.get(User, application.user_id)
    return RegistrationApplicationView.model_validate(application).model_copy(
        update={"username": user.username, "display_name": user.display_name}
    )
