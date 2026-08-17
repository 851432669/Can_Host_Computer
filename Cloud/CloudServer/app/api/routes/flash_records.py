"""上位机上报及管理员查询烧录历史。"""

from datetime import datetime

from fastapi import APIRouter, Query, status

from app.api.dependencies import AdminUser, CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.flash_records import FlashRecordCreate, FlashRecordView
from app.services.flash_records import FlashRecordService


router = APIRouter(prefix="/flash-records", tags=["烧录记录"])


@router.post("", response_model=FlashRecordView, status_code=status.HTTP_201_CREATED)
def create_record(payload: FlashRecordCreate, user: CurrentUser, db: DbSession):
    """创建或保存create record相关数据或处理结果。"""
    return FlashRecordService(db).ingest(payload, user)


@router.get("", response_model=Page[FlashRecordView])
def list_records(
    _admin: AdminUser,
    db: DbSession,
    device_uid: str | None = Query(default=None, pattern=r"^[0-9a-fA-F]{24}$"),
    operator_username: str | None = Query(default=None, max_length=80),
    record_status: str | None = Query(
        default=None, alias="status", pattern=r"^(SUCCEEDED|FAILED|INTERRUPTED)$"
    ),
    started_from: datetime | None = None,
    started_to: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """查询并返回list records相关数据或处理结果。"""
    return FlashRecordService(db).search(
        device_uid=device_uid,
        operator_username=operator_username,
        status=record_status,
        started_from=started_from,
        started_to=started_to,
        page=page,
        page_size=page_size,
    )
