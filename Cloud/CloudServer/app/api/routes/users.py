"""管理员账号查询接口。审批状态机后续在独立 authorization 模块实现。"""

from fastapi import APIRouter, Query

from app.api.dependencies import AdminUser, DbSession
from app.repositories.users import UserRepository
from app.schemas.common import Page
from app.schemas.users import UserView
from app.schemas.account_admin import AccountAuthorizationUpdate
from app.services.account_admin import AccountAdminService
from app.repositories.sessions import SessionRepository


router = APIRouter(prefix="/admin/users", tags=["管理员-账号"])


@router.get("", response_model=Page[UserView])
def list_users(
    _admin: AdminUser,
    db: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    repository = UserRepository(db)
    items = repository.list_registered(
        offset=(page - 1) * page_size, limit=page_size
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
        total=repository.count_registered(),
        page=page,
        page_size=page_size,
    )


@router.patch("/{public_id}/authorization", response_model=UserView)
def update_user_authorization(
    public_id: str, payload: AccountAuthorizationUpdate,
    admin: AdminUser, db: DbSession,
):
    return AccountAdminService(db).update_authorization(public_id, payload, admin)


@router.post("/{public_id}/revoke", response_model=UserView)
def revoke_user_authorization(
    public_id: str, admin: AdminUser, db: DbSession,
):
    return AccountAdminService(db).revoke_authorization(public_id, admin)
