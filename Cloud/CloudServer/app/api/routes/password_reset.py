"""登录前密码重置申请、查询与完成接口。"""

from fastapi import APIRouter, status

from app.api.dependencies import DbSession
from app.schemas.password_reset import (
    PasswordResetAccepted, PasswordResetApply, PasswordResetComplete,
    PasswordResetStatus, PasswordResetStatusRequest,
)
from app.services.password_reset import PasswordResetService

router = APIRouter(prefix="/password-reset", tags=["忘记密码"])

@router.post("/apply", response_model=PasswordResetAccepted, status_code=status.HTTP_201_CREATED)
def apply_password_reset(payload: PasswordResetApply, db: DbSession):
    return PasswordResetService(db).apply(payload)

@router.post("/{public_id}/status", response_model=PasswordResetStatus)
def password_reset_status(public_id: str, payload: PasswordResetStatusRequest, db: DbSession):
    return PasswordResetService(db).status(public_id, payload)

@router.post("/{public_id}/complete", response_model=PasswordResetStatus)
def complete_password_reset(public_id: str, payload: PasswordResetComplete, db: DbSession):
    return PasswordResetService(db).complete(public_id, payload)
