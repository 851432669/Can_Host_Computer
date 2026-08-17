"""管理员审核授权申请。私钥签名不在网页或此模块中执行。"""

from fastapi import APIRouter, Query

from app.api.dependencies import AdminUser, DbSession
from app.repositories.authorizations import AuthorizationRepository
from app.schemas.authorizations import AuthorizationView, ReviewRequest
from app.schemas.authorizations import (
    AuthorizationResult,
    SignatureSubmit,
    SigningKeyCreate,
    SigningKeyView,
    SigningPayloadView,
)
from app.schemas.common import Page
from app.services.authorizations import AuthorizationService
from app.services.signing import SigningService
from app.db.models.user import User


router = APIRouter(prefix="/admin/authorizations", tags=["管理员-授权申请"])


@router.get("", response_model=Page[AuthorizationView])
def list_requests(
    _admin: AdminUser,
    db: DbSession,
    request_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """查询并返回list requests相关数据或处理结果。"""
    items, total = AuthorizationRepository(db).list_by_status(
        request_status, (page - 1) * page_size, page_size
    )
    views = []
    for item in items:
        user = db.get(User, item.user_id)
        views.append(
            AuthorizationView.model_validate(item).model_copy(
                update={
                    "username": user.username if user else None,
                    "display_name": user.display_name if user else None,
                }
            )
        )
    return Page[AuthorizationView](
        items=views,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/{public_id}/review", response_model=AuthorizationView)
def review_request(
    public_id: str, payload: ReviewRequest, admin: AdminUser, db: DbSession
):
    """更新review request相关数据或处理结果。"""
    return AuthorizationService(db).review(public_id, payload, admin)


@router.get("/{public_id}/signing-payload", response_model=SigningPayloadView)
def get_signing_payload(public_id: str, _admin: AdminUser, db: DbSession):
    """签发工具下载服务器冻结的原始载荷，不在客户端重新拼字段。"""
    return SigningService(db).signing_payload(public_id)


@router.post("/{public_id}/signature", response_model=AuthorizationResult)
def submit_signature(
    public_id: str, payload: SignatureSubmit, admin: AdminUser, db: DbSession
):
    """创建或保存submit signature相关数据或处理结果。"""
    return SigningService(db).submit_signature(public_id, payload, admin)


@router.post("/signing-keys", response_model=SigningKeyView)
def register_signing_key(
    payload: SigningKeyCreate, admin: AdminUser, db: DbSession
):
    """创建或保存register signing key相关数据或处理结果。"""
    return SigningService(db).register_key(payload, admin)


@router.get("/signing-keys", response_model=list[SigningKeyView])
def list_signing_keys(_admin: AdminUser, db: DbSession):
    """查询并返回list signing keys相关数据或处理结果。"""
    return AuthorizationRepository(db).list_keys()
