"""Cloud 上位机正式入口：保留服务器选择，设备操作统一经登录后的 GUI。"""

from __future__ import annotations

import argparse
import os
import sys
from app.software_version import SOFTWARE_VERSION


def main() -> None:
    """解析 GUI 启动配置；禁止旧命令行绕过账号校验和加密审计。"""
    parser = argparse.ArgumentParser(
        description="STM32 CAN 升级上位机（请登录图形界面执行设备操作）",
    )
    parser.add_argument("--version", action="version", version=SOFTWARE_VERSION)
    parser.add_argument("--check-security-components", action="store_true",
                        help="只检查发行包安全组件，不登录、不打开 CAN")
    parser.add_argument("action", nargs="?", choices=("gui",), default="gui")
    server_group = parser.add_mutually_exclusive_group()
    server_group.add_argument(
        "--local-server", action="store_true",
        help="GUI连接本机测试服务器 http://127.0.0.1:8080",
    )
    server_group.add_argument(
        "--server-url",
        help="GUI连接指定测试服务器，例如 http://192.168.1.10:8080",
    )
    args = parser.parse_args()
    from app.security.native_runtime import verify_native_runtime
    verify_native_runtime("cloud")
    if args.check_security_components:
        from app.security.component_selfcheck import check_component_operations
        check_component_operations()
        print("安全组件校验通过" if getattr(sys, "frozen", False) else "源码模式，不执行发行包原生校验")
        if getattr(sys, "frozen", False):
            print(f"CAN_SECURITY_SELF_CHECK_V1:cloud:{SOFTWARE_VERSION}")
        return
    os.environ["CAN_VIRTUAL_EDITION"] = "CLOUD"

    # 解析成功后才加载 GUI；本地测试参数不会提供免登录的设备操作入口。
    from app.cloud_auth.server_config import resolve_cloud_server_url
    from app.gui_pyqt import run_gui

    raise SystemExit(run_gui(
        resolve_cloud_server_url(args.server_url, local_test=args.local_server),
        local_test=args.local_server,
    ))


if __name__ == "__main__":
    main()
