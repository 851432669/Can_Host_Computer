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
    return WebAdminWorkflowService(db).apply_registration(payload)


@router.post("/web-admin/registration/{public_id}/status", response_model=WebAdminWorkflowStatus)
def registration_status(public_id: str, payload: WebAdminWorkflowClaim, db: DbSession):
    return WebAdminWorkflowService(db).registration_status(public_id, payload)


@router.post("/web-admin/password-reset/apply", response_model=WebAdminWorkflowAccepted, status_code=201)
def apply_password_reset(payload: WebAdminPasswordResetApply, db: DbSession):
    return WebAdminWorkflowService(db).apply_password_reset(payload)


@router.post("/web-admin/password-reset/{public_id}/status", response_model=WebAdminWorkflowStatus)
def password_reset_status(public_id: str, payload: WebAdminWorkflowClaim, db: DbSession):
    return WebAdminWorkflowService(db).password_reset_status(public_id, payload)


@router.post("/web-admin/password-reset/{public_id}/complete", response_model=WebAdminWorkflowStatus)
def complete_password_reset(public_id: str, payload: WebAdminPasswordResetComplete, db: DbSession):
    return WebAdminWorkflowService(db).complete_password_reset(public_id, payload)


def _application_page(items, total, page, page_size, db):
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
    items, total = WebAdminApplicationRepository(db).list_registrations(
        application_status, (page - 1) * page_size, page_size
    )
    return _application_page(items, total, page, page_size, db)


@router.post("/admin/web-admin/registrations/{public_id}/decision")
def decide_registration(public_id: str, payload: WebAdminDecision, admin: SuperAdminUser, db: DbSession):
    item = WebAdminWorkflowService(db).decide_registration(public_id, payload, admin)
    return {"public_id": item.public_id, "status": item.status}


@router.get("/admin/web-admin/password-resets", response_model=Page[WebAdminApplicationView])
def list_password_resets(_admin: SuperAdminUser, db: DbSession, application_status: str | None = Query(default=None, alias="status"), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    items, total = WebAdminApplicationRepository(db).list_password_resets(
        application_status, (page - 1) * page_size, page_size
    )
    return _application_page(items, total, page, page_size, db)


@router.post("/admin/web-admin/password-resets/{public_id}/decision")
def decide_password_reset(public_id: str, payload: WebAdminDecision, admin: SuperAdminUser, db: DbSession):
    item = WebAdminWorkflowService(db).decide_password_reset(public_id, payload, admin)
    return {"public_id": item.public_id, "status": item.status}
