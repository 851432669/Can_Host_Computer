"""管理员工具兼容入口：统一打开日志解析与账号签发窗口。"""
from pathlib import Path
import sys
root = Path(__file__).resolve().parents[2]
if not getattr(sys, "frozen", False):
    sys.path[:0] = [str(root / "Local/CanPython_Local"), str(root / "Tools/CanAuditViewer")]
from admin_tool.window import AdminWindow  # 保留既有脚本导入接口。

def main():
    """所有正常入口复用相同管理员窗口和生命周期。"""
    import argparse
    from app.software_version import SOFTWARE_VERSION
    parser = argparse.ArgumentParser(description="CAN管理员工具")
    parser.add_argument("--version", action="version", version=SOFTWARE_VERSION)
    parser.add_argument("--check-startup", action="store_true")
    args = parser.parse_args()
    from viewer.application import run
    return run(check_startup=args.check_startup)

if __name__ == "__main__":
    raise SystemExit(main())
