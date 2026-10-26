"""Local 上位机正式入口：所有设备操作必须经过登录后的图形界面。"""

from __future__ import annotations

import argparse
import os
import sys
from app.software_version import SOFTWARE_VERSION


def main() -> None:
    """仅启动 GUI；旧烧写命令在加载界面、打开 CAN 之前即被拒绝。"""
    parser = argparse.ArgumentParser(
        description="STM32 CAN 升级上位机（请登录图形界面执行设备操作）",
    )
    # 保留旧快捷方式中的 gui 参数，不再提供绕过登录和审计的设备命令。
    parser.add_argument("--version", action="version", version=SOFTWARE_VERSION)
    parser.add_argument("--check-security-components", action="store_true",
                        help="只检查发行包安全组件，不登录、不打开 CAN")
    parser.add_argument("action", nargs="?", choices=("gui",), default="gui")
    args = parser.parse_args()
    from app.security.native_runtime import verify_native_runtime
    verify_native_runtime("local")
    if args.check_security_components:
        from app.security.component_selfcheck import check_component_operations
        check_component_operations()
        print("安全组件校验通过" if getattr(sys, "frozen", False) else "源码模式，不执行发行包原生校验")
        if getattr(sys, "frozen", False):
            print(f"CAN_SECURITY_SELF_CHECK_V1:local:{SOFTWARE_VERSION}")
        return
    os.environ["CAN_VIRTUAL_EDITION"] = "LOCAL"

    # 解析成功后才加载 Qt，非法命令不会初始化 GUI 或 CAN 硬件。
    from app.gui_pyqt import run_gui

    raise SystemExit(run_gui())


if __name__ == "__main__":
    main()
