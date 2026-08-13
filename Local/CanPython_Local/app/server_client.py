"""兼容入口；服务器实现位于 ``app.network.upgrade_server``。"""

from .network.upgrade_server import UpgradeServerClient

__all__ = ["UpgradeServerClient"]
