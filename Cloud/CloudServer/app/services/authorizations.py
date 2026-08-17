"""授权申请审核规则。审核通过时冻结待签载荷，之后不可被修改。"""

import secrets

from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utc_now
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.authorizations import AuthorizationRepository
from app.schemas.authorizations import ReviewRequest
from app.services.errors import BusinessError
from app.services.signing_payload import payload_sha256


ROLE_PERMISSIONS = {
    "OPERATOR": ["flash.execute", "records.read.own"],
    "ADMIN": ["*"],
}


def _iso_utc(value) -> str:
    """执行iso utc内部辅助逻辑。"""
    return ensure_utc(value).isoformat(timespec="seconds").replace("+00:00", "Z")


class AuthorizationService:
    """集中实现 Authorization 相关业务规则与流程。"""
    def __init__(self, db: Session):
        """初始化 AuthorizationService，保存依赖并建立默认状态。"""
        self.db = db
        self.requests = AuthorizationRepository(db)
        self.audit = AuditRepository(db)

    def review(self, public_id: str, payload: ReviewRequest, admin: User):
        """审核授权申请并记录管理员决定。"""
        request = self.requests.by_public_id(public_id)
        if not request:
            raise BusinessError("授权申请不存在", code="REQUEST_NOT_FOUND", status_code=404)
        if request.status != "PENDING_REVIEW":
            raise BusinessError("当前状态不允许重复审核", code="INVALID_REQUEST_STATE", status_code=409)

        user = self.db.get(User, request.user_id)
        request.reviewed_by = admin.id
        request.reviewed_at = utc_now()
        request.review_comment = payload.comment
        if payload.decision == "APPROVE":
            if request.requested_expires_at is None:
                raise BusinessError(
                    "申请缺少授权到期时间", code="MISSING_EXPIRY", status_code=409
                )
            request.status = "PENDING_SIGNATURE"
            user.status = "PENDING_SIGNATURE"
            request.signing_nonce = secrets.token_hex(16)
            request.signing_payload = {
                "schema_version": 1,
                "request_id": request.public_id,
                "request_type": request.request_type,
                "user_id": user.public_id,
                "username_normalized": user.username_normalized,
                "role": user.role,
                "permissions": ROLE_PERMISSIONS.get(user.role, []),
                "machine_public_id": None,
                "issued_at": _iso_utc(request.reviewed_at),
                "expires_at": _iso_utc(request.requested_expires_at),
                "nonce": request.signing_nonce,
            }
            request.payload_sha256 = payload_sha256(request.signing_payload)
        else:
            request.status = "REJECTED"
            user.status = "REJECTED"
        self.audit.add(
            action=(
                "AUTHORIZATION_APPROVED"
                if payload.decision == "APPROVE"
                else "AUTHORIZATION_REJECTED"
            ),
            actor_user_id=admin.id,
            object_type="AUTHORIZATION_REQUEST",
            object_id=request.public_id,
            detail={"comment": payload.comment},
        )
        self.db.commit()
        return request
