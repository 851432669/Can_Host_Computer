"""审计事件写入封装。"""

from sqlalchemy.orm import Session

from app.db.models.audit import AuditEvent


class AuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(
        self,
        *,
        action: str,
        actor_user_id: int | None = None,
        object_type: str | None = None,
        object_id: str | None = None,
        result: str = "SUCCESS",
        ip_address: str | None = None,
        detail: dict | None = None,
    ) -> None:
        self.db.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                action=action,
                object_type=object_type,
                object_id=object_id,
                result=result,
                ip_address=ip_address,
                detail=detail or {},
            )
        )

