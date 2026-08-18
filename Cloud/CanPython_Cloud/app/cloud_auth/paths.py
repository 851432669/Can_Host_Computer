"""云端授权数据目录，兼容源码运行、测试和 PyInstaller。"""

import os
import re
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


def license_file_name(username: str | None = None) -> str:
    """生成账号独立的许可证文件名，避免不同账号互相覆盖。"""
    if not username:
        return "offline.canlic"
    # 服务端账号目前只允许字母、数字和下划线；这里仍做一次文件名净化，
    # 防止以后放宽账号规则时把路径分隔符等非法字符带入文件名。
    safe_username = re.sub(r"[^A-Za-z0-9_-]", "_", username.strip().casefold())
    if not safe_username:
        raise ValueError("账号不能为空")
    return f"offline_{safe_username}.canlic"


def runtime_license_path(
    executable: bool | None = None, username: str | None = None,
) -> Path:
    """返回 EXE 同级的许可证路径；传入账号时使用账号独立文件。"""
    return runtime_root(executable) / license_file_name(username)
