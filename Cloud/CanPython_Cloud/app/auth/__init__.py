"""角色权限兼容包；云版不再加载已停用的本地签发授权实现。"""

from .permissions import RolePermissions, permissions_for_role

__all__ = ["RolePermissions", "permissions_for_role"]
