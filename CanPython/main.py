"""STM32F103 CAN bootloader host (PEAK PCAN, 125 kbit/s).

Install dependency:  py -m pip install python-can
Run GUI:            py main.py
Run CLI:            py main.py flash path\to\app.bin
"""

from __future__ import annotations

import argparse
import binascii
import queue
import struct
import threading
import time
from pathlib import Path

import can

CAN_ID_COMMAND = 0x600
CAN_ID_DATA = 0x601
CAN_ID_RESPONSE = 0x580
CAN_ID_APP_COMMAND = 0x602

CMD_JUMP_APP = 0x01
CMD_ENTER_UPDATE = 0x02
CMD_RESET_BOOT = 0x03
CMD_START = 0x10
CMD_DATA = 0x11
CMD_FINISH = 0x12
CMD_ABORT = 0x13

STATUS_TEXT = {
    0x00: "成功",
    0x01: "未知命令",
    0x02: "状态不允许",
    0x03: "长度错误",
    0x04: "Flash 擦写失败",
    0x05: "帧序号错误",
    0x06: "CRC32 校验失败",
    0x07: "App 无效",
}


class BootloaderError(RuntimeError):
    pass


class CanBootHost:
    def __init__(self, channel: str = "PCAN_USBBUS1", bitrate: int = 125_000):
        self.bus = can.Bus(interface="pcan", channel=channel, bitrate=bitrate)

    def close(self) -> None:
        self.bus.shutdown()

    def _discard_rx(self) -> None:
        while self.bus.recv(timeout=0) is not None:
            pass

    def _request(
        self,
        arbitration_id: int,
        payload: bytes,
        expected_command: int,
        timeout: float = 2.0,
        retries: int = 3,
    ) -> tuple[int, int, int]:
        for _ in range(retries):
            self.bus.send(can.Message(arbitration_id=arbitration_id,
                                      is_extended_id=False, data=payload), timeout=0.5)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                msg = self.bus.recv(timeout=max(0.0, deadline - time.monotonic()))
                if msg and msg.arbitration_id == CAN_ID_RESPONSE and len(msg.data) == 8:
                    command, status, sequence, value = struct.unpack("<BBHI", bytes(msg.data))
                    if command == expected_command:
                        return status, sequence, value
        raise BootloaderError(f"等待命令 0x{expected_command:02X} 应答超时")

    @staticmethod
    def _check(command: int, reply: tuple[int, int, int]) -> tuple[int, int]:
        status, sequence, value = reply
        if status:
            detail = STATUS_TEXT.get(status, f"未知状态 0x{status:02X}")
            raise BootloaderError(
                f"命令 0x{command:02X} 失败：{detail}，序号={sequence}，值=0x{value:08X}"
            )
        return sequence, value

    def enter_update(self) -> None:
        self._discard_rx()
        self._check(CMD_ENTER_UPDATE, self._request(
            CAN_ID_COMMAND, bytes((CMD_ENTER_UPDATE, 0xA5)), CMD_ENTER_UPDATE))

    def jump_app(self) -> None:
        self._discard_rx()
        self._check(CMD_JUMP_APP, self._request(
            CAN_ID_COMMAND, bytes((CMD_JUMP_APP, 0xA5)), CMD_JUMP_APP))

    def reset_app_to_boot(self) -> None:
        self.bus.send(can.Message(arbitration_id=CAN_ID_APP_COMMAND,
                                  is_extended_id=False,
                                  data=bytes((CMD_RESET_BOOT, 0xA5))))

    def flash(self, bin_path: str | Path, progress=lambda done, total: None) -> None:
        firmware = Path(bin_path).read_bytes()
        if not 8 <= len(firmware) <= 0x8000:
            raise BootloaderError(f"BIN 大小必须为 8..32768 字节，当前为 {len(firmware)}")
        crc = binascii.crc32(firmware) & 0xFFFFFFFF

        self.enter_update()
        start = bytes((CMD_START,)) + struct.pack("<HI", len(firmware), crc)
        self._check(CMD_START, self._request(
            CAN_ID_COMMAND, start, CMD_START, timeout=8.0, retries=2))

        for sequence, offset in enumerate(range(0, len(firmware), 4)):
            chunk = firmware[offset:offset + 4]
            payload = struct.pack("<BHB", CMD_DATA, sequence, len(chunk)) + chunk
            status, ack_sequence, written = self._request(
                CAN_ID_DATA, payload, CMD_DATA, timeout=1.0, retries=4)
            self._check(CMD_DATA, (status, ack_sequence, written))
            if ack_sequence != sequence or written != offset + len(chunk):
                raise BootloaderError("Bootloader 返回的序号或已写字节数不匹配")
            progress(written, len(firmware))

        self._check(CMD_FINISH, self._request(
            CAN_ID_COMMAND, bytes((CMD_FINISH,)), CMD_FINISH, timeout=3.0))


def run_gui(channel: str) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("STM32 CAN Bootloader")
    root.resizable(False, False)
    path_var = tk.StringVar()
    status_var = tk.StringVar(value="请选择 App BIN 文件")
    progress_var = tk.DoubleVar(value=0)
    events: queue.Queue[tuple[str, object]] = queue.Queue()

    frame = ttk.Frame(root, padding=14)
    frame.grid()
    ttk.Label(frame, text="App BIN：").grid(row=0, column=0, sticky="w")
    ttk.Entry(frame, textvariable=path_var, width=58).grid(row=0, column=1, padx=6)
    ttk.Button(frame, text="浏览", command=lambda: path_var.set(
        filedialog.askopenfilename(filetypes=[("BIN 固件", "*.bin"), ("所有文件", "*.*")])
    )).grid(row=0, column=2)
    bar = ttk.Progressbar(frame, variable=progress_var, maximum=100, length=470)
    bar.grid(row=1, column=0, columnspan=3, pady=12)
    ttk.Label(frame, textvariable=status_var).grid(row=2, column=0, columnspan=3, sticky="w")

    def worker(action: str) -> None:
        host = None
        try:
            host = CanBootHost(channel)
            if action == "flash":
                host.flash(path_var.get(), lambda done, total:
                           events.put(("progress", (done, total))))
                events.put(("done", "刷写、CRC 校验完成，已跳转 App"))
            elif action == "jump":
                host.jump_app()
                events.put(("done", "已发送跳转 App 命令"))
            else:
                host.reset_app_to_boot()
                events.put(("done", "已发送 App 复位命令；复位后 Boot 等待选择"))
        except Exception as exc:
            events.put(("error", str(exc)))
        finally:
            if host:
                host.close()

    def start(action: str) -> None:
        if action == "flash" and not Path(path_var.get()).is_file():
            messagebox.showerror("错误", "请选择有效的 BIN 文件")
            return
        status_var.set("处理中…")
        progress_var.set(0)
        threading.Thread(target=worker, args=(action,), daemon=True).start()

    buttons = ttk.Frame(frame)
    buttons.grid(row=3, column=0, columnspan=3, pady=(12, 0))
    ttk.Button(buttons, text="升级并运行 App", command=lambda: start("flash")).pack(side="left", padx=5)
    ttk.Button(buttons, text="不升级，运行 App", command=lambda: start("jump")).pack(side="left", padx=5)
    ttk.Button(buttons, text="App 复位到 Boot", command=lambda: start("reset")).pack(side="left", padx=5)

    def poll_events() -> None:
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "progress":
                    done, total = value
                    progress_var.set(done * 100 / total)
                    status_var.set(f"正在写入：{done}/{total} 字节 ({done * 100 // total}%)")
                elif kind == "done":
                    progress_var.set(100)
                    status_var.set(str(value))
                    messagebox.showinfo("完成", str(value))
                else:
                    status_var.set("操作失败")
                    messagebox.showerror("错误", str(value))
        except queue.Empty:
            pass
        root.after(100, poll_events)

    root.after(100, poll_events)
    root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser(description="STM32 CAN Bootloader 上位机")
    parser.add_argument("action", nargs="?", choices=("gui", "flash", "jump", "reset"), default="gui")
    parser.add_argument("bin", nargs="?")
    parser.add_argument("--channel", default="PCAN_USBBUS1")
    args = parser.parse_args()
    if args.action == "gui":
        run_gui(args.channel)
        return
    host = CanBootHost(args.channel)
    try:
        if args.action == "flash":
            if not args.bin:
                parser.error("flash 操作需要 BIN 文件路径")
            host.flash(args.bin, lambda done, total: print(f"\r{done}/{total}", end="", flush=True))
            print("\n刷写完成，已跳转 App")
        elif args.action == "jump":
            host.jump_app()
        else:
            host.reset_app_to_boot()
    finally:
        host.close()


if __name__ == "__main__":
    main()
