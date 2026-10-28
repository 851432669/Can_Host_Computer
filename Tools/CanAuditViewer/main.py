"""独立日志查看器入口；不启动CAN、不登录云端、不自动导出明文。"""
from pathlib import Path
import sys

# 源码运行复用项目既有密码/轨迹模块；打包后这些模块由PyInstaller直接内置。
if not getattr(sys, "frozen", False):
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(root / "Local/CanPython_Local"), str(root / "Local/LocalAuthAdmin")]

def main():
    """应用入口只组装只读窗口，账号随机密钥仅在当前进程内使用。"""
    import argparse
    from app.software_version import SOFTWARE_VERSION
    parser = argparse.ArgumentParser(description="CAN加密日志查看器（只读）")
    parser.add_argument("--version", action="version", version=SOFTWARE_VERSION)
    parser.add_argument("--check-startup", action="store_true", help="验证Qt窗口初始化后自动退出")
    args = parser.parse_args()
    from viewer.application import run
    result = run(check_startup=args.check_startup)
    if args.check_startup and result == 0 and getattr(sys, "frozen", False):
        print(f"CAN_SECURITY_SELF_CHECK_V1:viewer:{SOFTWARE_VERSION}")
    return result

if __name__ == "__main__":
    raise SystemExit(main())
