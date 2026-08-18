"""CAN升级上位机入口。

默认启动连接正式云端的PyQt界面；可通过参数切换到本机测试服务器。
命令行CAN操作继续保留，便于自动化测试。
"""

from __future__ import annotations

import argparse

from app.can_host import CanBootHost
from app.cloud_auth.server_config import resolve_cloud_server_url
from app.domain.protocol import DEFAULT_KEY_PATH
from app.gui_pyqt import run_gui


def main() -> None:
    """解析命令行参数，并启动图形界面或指定的 CAN 升级操作。"""
    parser = argparse.ArgumentParser(description="STM32 CAN Bootloader 上位机")
    parser.add_argument("action", nargs="?", choices=("gui", "flash", "jump", "reset", "rollback"), default="gui")
    parser.add_argument("firmware", nargs="?", help=".bin/.hex/.ihx 固件路径")
    parser.add_argument(
        "--interface", default="pcan",
        help=("CAN接口：pcan，或zlg_usbcan_i/zlg_usbcan_ii/"
              "zlg_usbcan_e_u/zlg_usbcan_2e_u/zlg_usbcan_4e_u/"
              "zlg_usbcan_8e_u"),
    )
    parser.add_argument("--channel", default="PCAN_USBBUS1")
    parser.add_argument("--bitrate", type=int, default=125000)
    parser.add_argument("--key", default=str(DEFAULT_KEY_PATH), help="48字节AES/HMAC密钥文件")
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

    if args.action == "gui":
        raise SystemExit(run_gui(
            resolve_cloud_server_url(args.server_url, local_test=args.local_server),
            local_test=args.local_server,
        ))

    host = CanBootHost(args.interface, args.channel, args.bitrate)
    try:
        if args.action == "flash":
            if not args.firmware:
                parser.error("flash操作需要BIN或HEX文件路径")
            host.flash(args.firmware, args.key,
                       lambda done, total: print(f"\r{done}/{total}", end="", flush=True))
            print("\n安全刷写及HMAC校验完成，已跳转App")
        elif args.action == "jump":
            host.jump_app()
        elif args.action == "reset":
            host.reset_app_to_boot()
        else:
            slot = host.rollback_app()
            print(f"App切换完成，当前运行App {slot}")
    finally:
        host.close()


if __name__ == "__main__":
    main()
