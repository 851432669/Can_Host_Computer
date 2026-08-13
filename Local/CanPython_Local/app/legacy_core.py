"""旧版导入兼容层。

实现代码已经按职责迁移到 ``domain``、``firmware_tools``、``canbus``、
``services``、``network`` 和 ``gui``。本文件只为旧脚本保留原有导入名称，
不得再新增业务逻辑。
"""

from .domain.protocol import *
from .firmware_tools import (
    aes128_ctr,
    firmware_trace_metadata,
    load_firmware,
    load_firmware_key,
    load_intel_hex,
    make_secure_image,
)
from .network.upgrade_server import UpgradeServerClient
from .services.bootloader import CanBootHost


def run_gui() -> int:
    """延迟导入 Qt，避免命令行模式无意义地加载界面库。"""
    from .gui.main_window import run_gui as start_gui
    return start_gui()


__all__ = [
    "CanBootHost",
    "UpgradeServerClient",
    "aes128_ctr",
    "firmware_trace_metadata",
    "load_firmware",
    "load_firmware_key",
    "load_intel_hex",
    "make_secure_image",
    "run_gui",
]
