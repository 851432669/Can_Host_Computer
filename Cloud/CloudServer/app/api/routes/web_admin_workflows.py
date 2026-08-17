"""网页管理员公开申请入口和超级管理员审批接口。"""

from fastapi import APIRouter, Query, status

from app.api.dependencies import DbSession, SuperAdminUser
from app.db.models.user import User
from app.repositories.web_admin_applications import WebAdminApplicationRepository
from app.schemas.common import Page
from app.schemas.web_admin_workflows import (
    WebAdminApplicationView, WebAdminDecision, WebAdminPasswordResetApply,
    WebAdminPasswordResetComplete, WebAdminRegistrationApply,
    WebAdminWorkflowAccepted, WebAdminWorkflowClaim, WebAdminWorkflowStatus,
)
from app.services.web_admin_workflows import WebAdminWorkflowService


router = APIRouter(tags=["网页管理员申请"])


@router.post("/web-admin/registration/apply", response_model=WebAdminWorkflowAccepted, status_code=201)
def apply_registration(payload: WebAdminRegistrationApply, db: DbSession):
    """提交注册资料并保存待审核申请信息。"""
    return WebAdminWorkflowService(db).apply_registration(payload)


@router.post("/web-admin/registration/{public_id}/status", response_model=WebAdminWorkflowStatus)
def registration_status(public_id: str, payload: WebAdminWorkflowClaim, db: DbSession):
    """查询注册申请的最新审核状态。"""
    return WebAdminWorkflowService(db).registration_status(public_id, payload)


@router.post("/web-admin/password-reset/apply", response_model=WebAdminWorkflowAccepted, status_code=201)
def apply_password_reset(payload: WebAdminPasswordResetApply, db: DbSession):
    """提交密码重置申请并等待管理员审核。"""
    return WebAdminWorkflowService(db).apply_password_reset(payload)


@router.post("/web-admin/password-reset/{public_id}/status", response_model=WebAdminWorkflowStatus)
def password_reset_status(public_id: str, payload: WebAdminWorkflowClaim, db: DbSession):
    """查询密码重置申请的审核状态。"""
    return WebAdminWorkflowService(db).password_reset_status(public_id, payload)


@router.post("/web-admin/password-reset/{public_id}/complete", response_model=WebAdminWorkflowStatus)
def complete_password_reset(public_id: str, payload: WebAdminPasswordResetComplete, db: DbSession):
    """审核通过后提交并保存新密码。"""
    return WebAdminWorkflowService(db).complete_password_reset(public_id, payload)


def _application_page(items, total, page, page_size, db):
    """执行application page内部辅助逻辑。"""
    return Page[WebAdminApplicationView](
        items=[WebAdminApplicationView(
            public_id=item.public_id,
            username=db.get(User, item.user_id).username,
            display_name=db.get(User, item.user_id).display_name,
            status=item.status, requested_at=item.requested_at,
            reviewed_at=item.reviewed_at, rejection_reason=item.rejection_reason,
        ) for item in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/admin/web-admin/registrations", response_model=Page[WebAdminApplicationView])
def list_registrations(_admin: SuperAdminUser, db: DbSession, application_status: str | None = Query(default=None, alias="status"), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """查询并返回list registrations相关数据或处理结果。"""
    items, total = WebAdminApplicationRepository(db).list_registrations(
        application_status, (page - 1) * page_size, page_size
    )
    return _application_page(items, total, page, page_size, db)


@router.post("/admin/web-admin/registrations/{public_id}/decision")
def decide_registration(public_id: str, payload: WebAdminDecision, admin: SuperAdminUser, db: DbSession):
    """更新decide registration相关数据或处理结果。"""
    item = WebAdminWorkflowService(db).decide_registration(public_id, payload, admin)
    return {"public_id": item.public_id, "status": item.status}


@router.get("/admin/web-admin/password-resets", response_model=Page[WebAdminApplicationView])
def list_password_resets(_admin: SuperAdminUser, db: DbSession, application_status: str | None = Query(default=None, alias="status"), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """查询并返回list password resets相关数据或处理结果。"""
    items, total = WebAdminApplicationRepository(db).list_password_resets(
        application_status, (page - 1) * page_size, page_size
    )
    return _application_page(items, total, page, page_size, db)


@router.post("/admin/web-admin/password-resets/{public_id}/decision")
def decide_password_reset(public_id: str, payload: WebAdminDecision, admin: SuperAdminUser, db: DbSession):
    """更新decide password reset相关数据或处理结果。"""
    item = WebAdminWorkflowService(db).decide_password_reset(public_id, payload, admin)
    return {"public_id": item.public_id, "status": item.status}
