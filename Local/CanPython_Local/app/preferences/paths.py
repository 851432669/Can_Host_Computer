"""偏好路径与环境隔离；不依赖Qt，也不把密码或服务器地址写入文件名。"""
import hashlib
import os
from pathlib import Path


def login_preferences(kind: str, data_dir: Path | None = None, server_url: str = ""):
    """由登录窗口调用，返回独立文件及保护命名空间；升级EXE后仍使用原数据目录。"""
    if kind not in ("local", "cloud"):
        raise ValueError("未知登录环境")
    if data_dir is None:
        override = os.environ.get("CAN_UPGRADE_DATA_DIR")
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        data_dir = Path(override) if override else base / "STM32CANUpgrade/data"
    namespace = kind
    if kind == "cloud":
        digest = hashlib.sha256(server_url.strip().rstrip("/").encode("utf-8")).hexdigest()[:16]
        namespace += "_" + digest
    from .login_store import LoginPreferences
    return LoginPreferences(Path(data_dir) / f"login_preferences_{namespace}.json", namespace)

