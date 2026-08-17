"""烧录结果幂等入库和分页查询用例。"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.db.models.flash_record import FlashRecord
from app.db.models.user import User
from app.repositories.audit import AuditRepository
from app.repositories.flash_records import FlashRecordRepository
from app.schemas.common import Page
from app.schemas.flash_records import FlashRecordCreate, FlashRecordView
from app.core.time import ensure_utc


class FlashRecordService:
    """集中实现 FlashRecord 相关业务规则与流程。"""
    def __init__(self, db: Session):
        """初始化 FlashRecordService，保存依赖并建立默认状态。"""
        self.db = db
        self.records = FlashRecordRepository(db)
        self.audit = AuditRepository(db)

    def ingest(self, payload: FlashRecordCreate, operator: User) -> FlashRecord:
        """幂等接收并保存上位机上传的烧录记录。"""
        existing = self.records.by_event_id(payload.event_id)
        if existing:
            # 客户端断网补传可能重复提交，同一 event_id 直接返回已有记录。
            return existing
        values = payload.model_dump()
        values["device_uid"] = payload.device_uid.upper()
        values["firmware_sha256"] = payload.firmware_sha256.lower()
        # MySQL DATETIME不保留时区，入库前必须换算成UTC墙上时间。
        values["started_at"] = ensure_utc(payload.started_at)
        values["completed_at"] = (
            ensure_utc(payload.completed_at) if payload.completed_at else None
        )
        record = FlashRecord(
            **values,
            operator_user_id=operator.id,
            operator_username=operator.username,
        )
        self.records.add(record)
        self.audit.add(
            action="FLASH_RECORD_INGESTED",
            actor_user_id=operator.id,
            object_type="FLASH_RECORD",
            object_id=record.public_id,
            detail={"status": record.status, "device_uid": record.device_uid},
        )
        self.db.commit()
        return record

    def search(
        self,
        *,
        device_uid: str | None,
        operator_username: str | None,
        status: str | None,
        started_from: datetime | None,
        started_to: datetime | None,
        page: int,
        page_size: int,
    ) -> Page[FlashRecordView]:
        """查询并返回search相关数据或处理结果。"""
        started_from = ensure_utc(started_from) if started_from else None
        started_to = ensure_utc(started_to) if started_to else None
        items, total = self.records.search(
            device_uid=device_uid,
            operator_username=operator_username,
            status=status,
            started_from=started_from,
            started_to=started_to,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        return Page[FlashRecordView](
            items=[FlashRecordView.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )
