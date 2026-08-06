"""兼容入口；升级业务实现位于 ``app.services.bootloader``。"""

from .services.bootloader import CanBootHost

__all__ = ["CanBootHost"]
