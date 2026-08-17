"""登录前可访问的注册和许可证领取接口。"""

from fastapi import APIRouter, status

from app.api.dependencies import DbSession
from app.schemas.registration import (
    LicenseClaim,
    LicenseDownload,
    RegistrationAccepted,
    RegistrationApply,
    RegistrationStatus,
    RegistrationStatusRequest,
)
from app.services.registration import RegistrationService


router = APIRouter(prefix="/registration", tags=["在线注册与许可证"])


@router.post("/apply", response_model=RegistrationAccepted, status_code=status.HTTP_201_CREATED)
def apply_registration(payload: RegistrationApply, db: DbSession):
    """提交注册资料并保存待审核申请信息。"""
    return RegistrationService(db).apply(payload)


@router.post("/{public_id}/status", response_model=RegistrationStatus)
def registration_status(
    public_id: str, payload: RegistrationStatusRequest, db: DbSession
):
    """查询注册申请的最新审核状态。"""
    return RegistrationService(db).status(public_id, payload)


@router.post("/{public_id}/claim", response_model=LicenseDownload)
def claim_license(public_id: str, payload: LicenseClaim, db: DbSession):
    """领取审核通过后由服务器签发的离线许可证。"""
    return RegistrationService(db).claim(public_id, payload)
