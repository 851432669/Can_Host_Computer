"""CAN升级上位机入口。

默认启动离线PyQt界面，不依赖MySQL或FastAPI。命令行模式继续保留，便于自动化测试。
"""

from __future__ import annotations

import argparse

from app.can_host import CanBootHost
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
    args = parser.parse_args()

    if args.action == "gui":
        raise SystemExit(run_gui())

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
