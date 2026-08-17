"""仅超级管理员可使用的网页管理员账号维护接口。"""

from fastapi import APIRouter, Query

from app.api.dependencies import DbSession, SuperAdminUser
from app.schemas.common import Page
from app.schemas.users import UserView
from app.schemas.web_admin_accounts import WebAdminAccountUpdate
from app.services.web_admin_accounts import WebAdminAccountService


router = APIRouter(prefix="/admin/web-admin/accounts", tags=["超级管理员-网页账号"])


@router.get("", response_model=Page[UserView])
def list_accounts(_admin: SuperAdminUser, db: DbSession, username: str | None = Query(None, max_length=80), account_status: str | None = Query(None, alias="status", pattern=r"^(ACTIVE|DISABLED)$"), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """查询并返回list accounts相关数据或处理结果。"""
    return WebAdminAccountService(db).list(username, account_status, page, page_size)


@router.patch("/{public_id}/authorization", response_model=UserView)
def save_account(public_id: str, payload: WebAdminAccountUpdate, admin: SuperAdminUser, db: DbSession):
    """创建或保存save account相关数据或处理结果。"""
    return WebAdminAccountService(db).save(public_id, payload, admin)


@router.post("/{public_id}/revoke", response_model=UserView)
def revoke_account(public_id: str, admin: SuperAdminUser, db: DbSession):
    """处理revoke account对应的业务流程。"""
    return WebAdminAccountService(db).revoke(public_id, admin)


@router.post("/{public_id}/soft-delete", response_model=UserView)
def soft_delete_account(public_id: str, admin: SuperAdminUser, db: DbSession):
    """处理soft delete account对应的业务流程。"""
    return WebAdminAccountService(db).soft_delete(public_id, admin)
