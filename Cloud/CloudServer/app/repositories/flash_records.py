"""烧录记录查询，event_id 唯一约束保证离线补传幂等。"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.flash_record import FlashRecord


class FlashRecordRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_event_id(self, event_id: str) -> FlashRecord | None:
        return self.db.scalar(
            select(FlashRecord).where(FlashRecord.event_id == event_id)
        )

    def add(self, record: FlashRecord) -> FlashRecord:
        self.db.add(record)
        self.db.flush()
        return record

    def search(
        self,
        *,
        device_uid: str | None,
        operator_username: str | None,
        status: str | None,
        started_from: datetime | None,
        started_to: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[FlashRecord], int]:
        filters = []
        if device_uid:
            filters.append(FlashRecord.device_uid == device_uid.upper())
        if operator_username:
            filters.append(
                func.lower(FlashRecord.operator_username).contains(
                    operator_username.strip().casefold()
                )
            )
        if status:
            filters.append(FlashRecord.status == status)
        if started_from:
            filters.append(FlashRecord.started_at >= started_from)
        if started_to:
            filters.append(FlashRecord.started_at <= started_to)

        items_stmt = (
            select(FlashRecord)
            .where(*filters)
            .order_by(FlashRecord.started_at.desc())
            .offset(offset)
            .limit(limit)
        )
        count_stmt = select(func.count(FlashRecord.id)).where(*filters)
        return list(self.db.scalars(items_stmt)), int(self.db.scalar(count_stmt) or 0)
