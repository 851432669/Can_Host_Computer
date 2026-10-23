"""发布范围声明；不包含服务器、固件、用户数据库和管理员私钥。"""
from pathlib import Path
from datetime import timezone, timedelta

ROOT = Path(__file__).resolve().parents[2]
# 北京时间固定 UTC+8；不依赖 Windows 默认未安装的 tzdata 数据包。
BEIJING = timezone(timedelta(hours=8))
RELEASE_AUTHOR = "Zeng_weibo"
PROJECTS = {
    "local": ("Local/CanPython_Local", "CAN升级上位机_Local", "CAN升级上位机.spec"),
    "cloud": ("Cloud/CanPython_Cloud", "CAN升级上位机_Cloud", "CAN升级上位机.spec"),
    "viewer": ("Tools/CanAuditViewer", "CAN加密日志查看器", "CAN加密日志查看器.spec"),
}


def runtime_paths():
    """构建及版本准备共同使用的两份运行时元数据，查看器复用 Local 模块。"""
    return [ROOT / PROJECTS[key][0] / "app/software_release.json"
            for key in ("local", "cloud")]


def available_executable(project, name, version):
    """prepare/release/build 共用输出检查：平铺 dist，同时保护历史版本目录中的 EXE。"""
    target = Path(project) / "dist" / f"{name}_v{version}.exe"
    for existing in (target, target.parent / f"v{version}" / target.name):
        if existing.exists():
            raise FileExistsError(f"发行文件已存在，禁止覆盖：{existing}")
    return target
