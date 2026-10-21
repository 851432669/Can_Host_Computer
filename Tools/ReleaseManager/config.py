"""发布范围声明；不包含服务器、固件、用户数据库和管理员私钥。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = {
    "local": ("Local/CanPython_Local", "CAN升级上位机_Local", "CAN升级上位机.spec"),
    "cloud": ("Cloud/CanPython_Cloud", "CAN升级上位机_Cloud", "CAN升级上位机.spec"),
    "viewer": ("Tools/CanAuditViewer", "CAN加密日志查看器", "CAN加密日志查看器.spec"),
}


def runtime_paths():
    """构建及版本准备共同使用的两份运行时元数据，查看器复用 Local 模块。"""
    return [ROOT / PROJECTS[key][0] / "app/software_release.json"
            for key in ("local", "cloud")]
