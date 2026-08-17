"""管理员账号查询接口。审批状态机后续在独立 authorization 模块实现。"""

from fastapi import APIRouter, Query

from app.api.dependencies import AdminUser, DbSession, SuperAdminUser
from app.repositories.users import UserRepository
from app.schemas.common import Page
from app.schemas.users import UserView
from app.schemas.account_admin import AccountAuthorizationUpdate
from app.services.account_admin import AccountAdminService
from app.repositories.sessions import SessionRepository
from app.services.roles import is_super_admin


router = APIRouter(prefix="/admin/users", tags=["管理员-账号"])


@router.get("", response_model=Page[UserView])
def list_users(
    admin: AdminUser,
    db: DbSession,
    username: str | None = Query(default=None, max_length=80),
    account_status: str | None = Query(
        default=None, alias="status",
        pattern=r"^(ACTIVE|DISABLED|DELETED|PENDING_LICENSE_CLAIM)$",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """查询并返回list users相关数据或处理结果。"""
    repository = UserRepository(db)
    if account_status == "DELETED" and not is_super_admin(admin.role):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="只有超级管理员可以查询已注销账号")
    include_deleted = is_super_admin(admin.role) and account_status == "DELETED"
    items, total = repository.search_registered(
        username=username, status=account_status,
        include_deleted=include_deleted,
        offset=(page - 1) * page_size, limit=page_size,
    )
    return Page[UserView](
        items=[
            UserView.model_validate(item).model_copy(update={
                "online_status": (
                    "ONLINE" if SessionRepository(db).user_is_online(item.id)
                    else "OFFLINE"
                )
            }) for item in items
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/{public_id}/authorization", response_model=UserView)
def update_user_authorization(
    public_id: str, payload: AccountAuthorizationUpdate,
    admin: AdminUser, db: DbSession,
):
    """更新update user authorization相关数据或处理结果。"""
    return AccountAdminService(db).update_authorization(public_id, payload, admin)


@router.post("/{public_id}/revoke", response_model=UserView)
def revoke_user_authorization(
    public_id: str, admin: AdminUser, db: DbSession,
):
    """处理revoke user authorization对应的业务流程。"""
    return AccountAdminService(db).revoke_authorization(public_id, admin)


@router.post("/{public_id}/soft-delete", response_model=UserView)
def soft_delete_user(public_id: str, admin: SuperAdminUser, db: DbSession):
    """逻辑注销账号并保留审计关联数据。"""
    return AccountAdminService(db).soft_delete(public_id, admin)
