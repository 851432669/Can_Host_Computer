"""账号角色和状态判断的单一事实来源。"""

from __future__ import annotations

from datetime import datetime


USER = "USER"
DEVICE_ADMIN = "DEVICE_ADMIN"
WEB_ADMIN = "WEB_ADMIN"
SUPER_ADMIN = "SUPER_ADMIN"


def is_web_admin(role: str) -> bool:
    """网页管理权限与上位机App切换权限严格分离。"""
    return str(role).upper() in {WEB_ADMIN, SUPER_ADMIN}


def is_super_admin(role: str) -> bool:
    """处理is super admin对应的业务流程。"""
    return str(role).upper() == SUPER_ADMIN


def license_role(role: str) -> str:
    """把数据库设备角色转换为许可证协议兼容的USER/ADMIN。"""
    normalized = str(role).upper()
    if normalized == USER:
        return "USER"
    if normalized == DEVICE_ADMIN:
        return "ADMIN"
    raise ValueError("网页管理员不能签发STM32升级许可证")


def account_can_login(status: str, deleted_at: datetime | object | None) -> bool:
    """逻辑注销优先级最高，任何角色都不能绕过。"""
    return str(status).upper() == "ACTIVE" and deleted_at is None
