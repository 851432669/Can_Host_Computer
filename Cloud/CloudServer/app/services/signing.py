"""工程师公钥登记、Ed25519 验签和账号激活。"""

from __future__ import annotations

import base64
import hashlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utc_now
from app.db.models.authorization import Authorization, SigningKey
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.authorizations import AuthorizationRepository
from app.schemas.authorizations import (
    AuthorizationResult,
    SignatureSubmit,
    SigningKeyCreate,
    SigningPayloadView,
)
from app.services.errors import BusinessError
from app.services.signing_payload import canonical_payload, payload_sha256


class SigningService:
    """集中实现 Signing 相关业务规则与流程。"""
    def __init__(self, db: Session):
        """初始化 SigningService，保存依赖并建立默认状态。"""
        self.db = db
        self.repository = AuthorizationRepository(db)
        self.audit = AuditRepository(db)

    def register_key(self, payload: SigningKeyCreate, admin: User) -> SigningKey:
        """创建或保存register key相关数据或处理结果。"""
        try:
            public_key = serialization.load_pem_public_key(
                payload.public_key_pem.encode("utf-8")
            )
        except ValueError as exc:
            raise BusinessError("公钥 PEM 格式无效", code="INVALID_PUBLIC_KEY") from exc
        if not isinstance(public_key, Ed25519PublicKey):
            raise BusinessError("只允许 Ed25519 公钥", code="UNSUPPORTED_KEY_TYPE")
        raw_key = public_key.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        fingerprint = hashlib.sha256(raw_key).hexdigest()
        existing = self.repository.key_by_fingerprint(fingerprint)
        if existing:
            return existing
        key = SigningKey(
            key_id=fingerprint[:16],
            name=payload.name,
            public_key_pem=payload.public_key_pem,
            fingerprint_sha256=fingerprint,
            created_by=admin.id,
        )
        try:
            self.repository.add_key(key)
            self.audit.add(
                action="SIGNING_KEY_REGISTERED",
                actor_user_id=admin.id,
                object_type="SIGNING_KEY",
                object_id=key.key_id,
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise BusinessError("公钥编号冲突", code="SIGNING_KEY_CONFLICT", status_code=409) from exc
        return key

    def signing_payload(self, request_id: str) -> SigningPayloadView:
        """处理signing payload对应的业务流程。"""
        request = self.repository.by_public_id(request_id)
        if not request:
            raise BusinessError("授权申请不存在", code="REQUEST_NOT_FOUND", status_code=404)
        if request.status != "PENDING_SIGNATURE" or not request.signing_payload:
            raise BusinessError("申请当前不处于待签状态", code="INVALID_REQUEST_STATE", status_code=409)
        user = self.db.get(User, request.user_id)
        raw_payload = canonical_payload(request.signing_payload)
        return SigningPayloadView(
            request_id=request.public_id,
            username=user.username,
            request_type=request.request_type,
            expires_at=ensure_utc(request.requested_expires_at),
            payload_base64=base64.b64encode(raw_payload).decode("ascii"),
            payload_sha256=request.payload_sha256,
        )

    def submit_signature(
        self, request_id: str, payload: SignatureSubmit, admin: User
    ) -> AuthorizationResult:
        """创建或保存submit signature相关数据或处理结果。"""
        request = self.repository.by_public_id(request_id)
        if not request:
            raise BusinessError("授权申请不存在", code="REQUEST_NOT_FOUND", status_code=404)
        existing = self.repository.authorization_by_request(request.id)
        if existing:
            return self._result(existing, request, self.db.get(User, request.user_id))
        if request.status != "PENDING_SIGNATURE" or not request.signing_payload:
            raise BusinessError("申请当前不处于待签状态", code="INVALID_REQUEST_STATE", status_code=409)
        key = self.repository.key_by_id(payload.key_id)
        if not key or key.status != "ACTIVE":
            raise BusinessError("签名公钥不存在或已停用", code="SIGNING_KEY_INACTIVE", status_code=403)
        try:
            signature = base64.b64decode(payload.signature_base64, validate=True)
        except ValueError as exc:
            raise BusinessError("签名 Base64 无效", code="INVALID_SIGNATURE_ENCODING") from exc
        if len(signature) != 64:
            raise BusinessError("Ed25519 签名必须为64字节", code="INVALID_SIGNATURE_LENGTH")
        raw_payload = canonical_payload(request.signing_payload)
        if payload_sha256(request.signing_payload) != request.payload_sha256:
            raise BusinessError("待签载荷摘要不一致", code="PAYLOAD_TAMPERED", status_code=409)
        public_key = serialization.load_pem_public_key(key.public_key_pem.encode("utf-8"))
        try:
            public_key.verify(signature, raw_payload)
        except InvalidSignature as exc:
            self.audit.add(
                action="AUTHORIZATION_SIGNATURE_REJECTED",
                actor_user_id=admin.id,
                object_type="AUTHORIZATION_REQUEST",
                object_id=request.public_id,
                result="FAILED",
            )
            self.db.commit()
            raise BusinessError("Ed25519 签名验证失败", code="INVALID_SIGNATURE", status_code=403) from exc

        user = self.db.get(User, request.user_id)
        issued_at = utc_now()
        authorization = Authorization(
            request_id=request.id,
            user_id=user.id,
            signing_key_id=key.id,
            role=user.role,
            permissions=request.signing_payload["permissions"],
            machine_public_id=request.signing_payload.get("machine_public_id"),
            nonce=request.signing_nonce,
            payload_sha256=request.payload_sha256,
            signature=signature,
            issued_at=issued_at,
            expires_at=ensure_utc(request.requested_expires_at),
        )
        self.repository.add_authorization(authorization)
        request.status = "COMPLETED"
        request.signed_at = issued_at
        user.status = "ACTIVE"
        user.authorization_expires_at = request.requested_expires_at
        self.audit.add(
            action="AUTHORIZATION_ACTIVATED",
            actor_user_id=admin.id,
            object_type="AUTHORIZATION",
            object_id=authorization.public_id,
            detail={"key_id": key.key_id, "request_id": request.public_id},
        )
        self.db.commit()
        return self._result(authorization, request, user, key.key_id)

    def _result(self, authorization, request, user, key_id: str | None = None):
        """执行result内部辅助逻辑。"""
        if key_id is None:
            key_id = self.db.get(SigningKey, authorization.signing_key_id).key_id
        return AuthorizationResult(
            public_id=authorization.public_id,
            request_id=request.public_id,
            username=user.username,
            key_id=key_id,
            issued_at=authorization.issued_at,
            expires_at=authorization.expires_at,
            status=authorization.status,
        )
