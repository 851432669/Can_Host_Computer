"""本地账号角色与上位机功能权限的集中定义。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RolePermissions:
    """描述登录角色可使用的高风险功能，避免权限判断散落在各个页面。"""

    can_switch_app: bool


def permissions_for_role(role: str) -> RolePermissions:
    """根据数据库角色生成权限；未知角色按普通用户处理，默认拒绝高风险操作。"""
    normalized = role.strip().upper()
    return RolePermissions(can_switch_app=(normalized == "ADMIN"))
