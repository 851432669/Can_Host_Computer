"""授权申请的数据访问。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.authorization import Authorization, AuthorizationRequest, SigningKey


class AuthorizationRepository:
    """封装 Authorization 数据的数据库访问操作。"""
    def __init__(self, db: Session):
        """初始化 AuthorizationRepository，保存依赖并建立默认状态。"""
        self.db = db

    def add(self, request: AuthorizationRequest) -> AuthorizationRequest:
        """创建或保存add相关数据或处理结果。"""
        self.db.add(request)
        self.db.flush()
        return request

    def by_public_id(self, public_id: str) -> AuthorizationRequest | None:
        """处理by public id对应的业务流程。"""
        return self.db.scalar(
            select(AuthorizationRequest).where(
                AuthorizationRequest.public_id == public_id
            )
        )

    def list_by_status(
        self, status: str | None, offset: int, limit: int
    ) -> tuple[list[AuthorizationRequest], int]:
        """查询并返回list by status相关数据或处理结果。"""
        filters = [AuthorizationRequest.status == status] if status else []
        statement = (
            select(AuthorizationRequest)
            .where(*filters)
            .order_by(AuthorizationRequest.requested_at.desc())
            .offset(offset)
            .limit(limit)
        )
        count = select(func.count(AuthorizationRequest.id)).where(*filters)
        return list(self.db.scalars(statement)), int(self.db.scalar(count) or 0)

    def key_by_id(self, key_id: str) -> SigningKey | None:
        """处理key by id对应的业务流程。"""
        return self.db.scalar(select(SigningKey).where(SigningKey.key_id == key_id))

    def key_by_fingerprint(self, fingerprint: str) -> SigningKey | None:
        """处理key by fingerprint对应的业务流程。"""
        return self.db.scalar(
            select(SigningKey).where(SigningKey.fingerprint_sha256 == fingerprint)
        )

    def add_key(self, key: SigningKey) -> SigningKey:
        """创建或保存add key相关数据或处理结果。"""
        self.db.add(key)
        self.db.flush()
        return key

    def list_keys(self) -> list[SigningKey]:
        """查询并返回list keys相关数据或处理结果。"""
        return list(self.db.scalars(select(SigningKey).order_by(SigningKey.id.desc())))

    def authorization_by_request(self, request_id: int) -> Authorization | None:
        """处理authorization by request对应的业务流程。"""
        return self.db.scalar(
            select(Authorization).where(Authorization.request_id == request_id)
        )

    def add_authorization(self, authorization: Authorization) -> Authorization:
        """创建或保存add authorization相关数据或处理结果。"""
        self.db.add(authorization)
        self.db.flush()
        return authorization
