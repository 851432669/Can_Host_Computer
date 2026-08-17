"""云端授权数据目录，兼容源码运行、测试和 PyInstaller。"""

import os
import sys
from pathlib import Path


def cloud_auth_data_dir() -> Path:
    """处理cloud auth data dir对应的业务流程。"""
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    if override:
        return Path(override) / "cloud_auth"
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return base / "STM32CANUpgrade" / "cloud_auth"


def runtime_root(executable: bool | None = None) -> Path:
    """源码时返回main.py目录，打包时返回EXE所在目录。"""
    frozen = bool(getattr(sys, "frozen", False)) if executable is None else executable
    if frozen:
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def runtime_license_path(executable: bool | None = None) -> Path:
    """处理runtime license path对应的业务流程。"""
    return runtime_root(executable) / "offline.canlic"
