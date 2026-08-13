"""本地账号、离线申请文件和管理员签名授权。"""

from .permissions import RolePermissions, permissions_for_role
from .service import AuthSession, LocalAuthorizationService

__all__ = [
    "AuthSession",
    "LocalAuthorizationService",
    "RolePermissions",
    "permissions_for_role",
]
