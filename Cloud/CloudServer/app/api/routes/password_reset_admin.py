"""网页管理员查询和审批密码重置申请。"""

from fastapi import APIRouter, Query

from app.api.dependencies import AdminUser, DbSession
from app.db.models.user import User
from app.repositories.password_resets import PasswordResetRepository
from app.schemas.common import Page
from app.schemas.password_reset import PasswordResetDecision, PasswordResetView
from app.services.password_reset import PasswordResetAdminService

router = APIRouter(prefix="/admin/password-resets", tags=["管理员-密码重置"])

@router.get("", response_model=Page[PasswordResetView])
def list_password_resets(_admin: AdminUser, db: DbSession,
                         reset_status: str | None = Query(default=None, alias="status"),
                         page: int = 1, page_size: int = 20):
    """查询并返回list password resets相关数据或处理结果。"""
    items, total = PasswordResetRepository(db).list(
        reset_status, (page - 1) * page_size, page_size
    )
    views = []
    for item in items:
        user = db.get(User, item.user_id)
        views.append(PasswordResetView.model_validate(item).model_copy(
            update={"username": user.username}
        ))
    return Page(items=views, total=total, page=page, page_size=page_size)

@router.post("/{public_id}/decision", response_model=PasswordResetView)
def decide_password_reset(public_id: str, payload: PasswordResetDecision,
                          admin: AdminUser, db: DbSession):
    """更新decide password reset相关数据或处理结果。"""
    item = PasswordResetAdminService(db).decide(public_id, payload, admin)
    user = db.get(User, item.user_id)
    return PasswordResetView.model_validate(item).model_copy(
        update={"username": user.username}
    )
