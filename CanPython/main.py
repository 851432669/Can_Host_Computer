"""STM32F103 CAN Bootloader 上位机，支持 BIN 和 Intel HEX。"""

from __future__ import annotations

import argparse
import binascii
import queue
import struct
import threading
import time
from pathlib import Path
from typing import Callable

import can

APP_ADDRESS = 0x08008000
APP_MAX_SIZE = 0x7C00

CAN_ID_COMMAND = 0x600
CAN_ID_DATA = 0x601
CAN_ID_RESPONSE = 0x580
CAN_ID_APP_COMMAND = 0x602
CAN_ID_APP_RESPONSE = 0x581

CMD_JUMP_APP = 0x01
CMD_ENTER_UPDATE = 0x02
CMD_RESET_BOOT = 0x03
CMD_START = 0x10
CMD_DATA = 0x11
CMD_FINISH = 0x12

STATUS_TEXT = {
    0x00: "成功",
    0x01: "未知命令",
    0x02: "当前状态不允许",
    0x03: "固件或数据长度错误",
    0x04: "Flash 擦写失败",
    0x05: "数据帧序号错误",
    0x06: "CRC32 校验失败",
    0x07: "App 向量表无效",
}

INTERFACES = {
    "PEAK PCAN": "pcan",
    "Vector": "vector",
    "Kvaser": "kvaser",
    "CANalyst-II": "canalystii",
    "SLCAN / CANable": "slcan",
    "SocketCAN": "socketcan",
}

DEFAULT_CHANNELS = {
    "pcan": "PCAN_USBBUS1",
    "vector": "0",
    "kvaser": "0",
    "canalystii": "0",
    "slcan": "COM3",
    "socketcan": "can0",
}


class BootloaderError(RuntimeError):
    pass


def load_intel_hex(path: Path) -> bytes:
    """将 Intel HEX 的 App 地址区域转换为从 APP_ADDRESS 开始的字节流。"""
    memory: dict[int, int] = {}
    address_base = 0
    eof_seen = False

    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise BootloaderError(f"无法读取 HEX 文件：{exc}") from exc

    for line_number, raw_line in enumerate(lines, 1):
        line = raw_line.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise BootloaderError(f"HEX 第 {line_number} 行缺少冒号")
        try:
            record = bytes.fromhex(line[1:])
        except ValueError as exc:
            raise BootloaderError(f"HEX 第 {line_number} 行包含非法字符") from exc
        if len(record) < 5 or len(record) != record[0] + 5:
            raise BootloaderError(f"HEX 第 {line_number} 行长度错误")
        if sum(record) & 0xFF:
            raise BootloaderError(f"HEX 第 {line_number} 行校验和错误")

        count = record[0]
        offset = (record[1] << 8) | record[2]
        record_type = record[3]
        payload = record[4:4 + count]

        if record_type == 0x00:
            absolute = address_base + offset
            for index, value in enumerate(payload):
                address = absolute + index
                old = memory.get(address)
                if old is not None and old != value:
                    raise BootloaderError(f"HEX 地址 0x{address:08X} 数据重复且不一致")
                memory[address] = value
        elif record_type == 0x01:
            eof_seen = True
            break
        elif record_type == 0x02:
            if count != 2:
                raise BootloaderError(f"HEX 第 {line_number} 行段地址长度错误")
            address_base = int.from_bytes(payload, "big") << 4
        elif record_type == 0x04:
            if count != 2:
                raise BootloaderError(f"HEX 第 {line_number} 行线性地址长度错误")
            address_base = int.from_bytes(payload, "big") << 16
        elif record_type in (0x03, 0x05):
            # 启动地址记录不参与 Flash 数据还原。
            continue
        else:
            raise BootloaderError(f"HEX 第 {line_number} 行使用不支持的记录类型 0x{record_type:02X}")

    if not eof_seen:
        raise BootloaderError("HEX 文件缺少 EOF 记录")
    if not memory:
        raise BootloaderError("HEX 文件没有数据记录")

    first = min(memory)
    last = max(memory)
    app_end = APP_ADDRESS + APP_MAX_SIZE
    if first < APP_ADDRESS or last >= app_end:
        raise BootloaderError(
            f"HEX 数据范围 0x{first:08X}..0x{last:08X} 超出 App 区 "
            f"0x{APP_ADDRESS:08X}..0x{app_end - 1:08X}"
        )
    if any((APP_ADDRESS + index) not in memory for index in range(8)):
        raise BootloaderError("HEX 在 0x08008000 起始位置缺少完整 App 向量表")

    # 地址空洞按擦除态 0xFF 填充，保证写入地址与 HEX 绝对地址一致。
    return bytes(memory.get(address, 0xFF) for address in range(APP_ADDRESS, last + 1))


def load_firmware(path_value: str | Path) -> bytes:
    path = Path(path_value)
    suffix = path.suffix.lower()
    if suffix == ".bin":
        try:
            firmware = path.read_bytes()
        except OSError as exc:
            raise BootloaderError(f"无法读取 BIN 文件：{exc}") from exc
    elif suffix in (".hex", ".ihx"):
        firmware = load_intel_hex(path)
    else:
        raise BootloaderError("固件格式必须是 .bin、.hex 或 .ihx")
    if not 8 <= len(firmware) <= APP_MAX_SIZE:
        raise BootloaderError(f"固件大小必须为 8..31744 字节，当前为 {len(firmware)}")
    return firmware


class CanBootHost:
    def __init__(self, interface: str, channel: str, bitrate: int):
        try:
            self.bus = can.Bus(interface=interface, channel=channel, bitrate=bitrate)
        except Exception as exc:
            raise BootloaderError(f"打开 CAN 硬件失败：{exc}") from exc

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
            try:
                self.bus.send(can.Message(arbitration_id=arbitration_id,
                                          is_extended_id=False, data=payload), timeout=0.5)
            except can.CanError as exc:
                raise BootloaderError(f"CAN 发送失败：{exc}") from exc
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                msg = self.bus.recv(timeout=max(0.0, deadline - time.monotonic()))
                if msg and msg.arbitration_id == CAN_ID_RESPONSE and len(msg.data) == 8:
                    command, status, sequence, value = struct.unpack("<BBHI", bytes(msg.data))
                    if command == expected_command:
                        return status, sequence, value
        raise BootloaderError(
            f"等待命令 0x{expected_command:02X} 应答超时；请检查板子模式、通道和波特率"
        )

    @staticmethod
    def _check(command: int, reply: tuple[int, int, int]) -> tuple[int, int]:
        status, sequence, value = reply
        if status:
            detail = STATUS_TEXT.get(status, f"未知状态 0x{status:02X}")
            raise BootloaderError(
                f"命令 0x{command:02X} 失败：{detail}，序号={sequence}，值=0x{value:08X}"
            )
        return sequence, value

    def enter_update(self, timeout: float = 2.0, retries: int = 3) -> None:
        self._discard_rx()
        self._check(CMD_ENTER_UPDATE, self._request(
            CAN_ID_COMMAND, bytes((CMD_ENTER_UPDATE, 0xA5)), CMD_ENTER_UPDATE,
            timeout=timeout, retries=retries))

    def prepare_update(self) -> None:
        """兼容板子当前处于 Boot 或 App 两种状态。"""
        try:
            # 先短暂探测 App。App 应答表示升级标志已经可靠写入，
            # 随后给 MCU 足够时间完成复位和 Boot 初始化。
            self.reset_app_to_boot(timeout=0.7)
            time.sleep(0.35)
        except BootloaderError:
            # App 没有应答通常表示板子已经在 Boot，继续发送升级选择命令。
            pass
        self.enter_update()

    def jump_app(self) -> None:
        self._discard_rx()
        self._check(CMD_JUMP_APP, self._request(
            CAN_ID_COMMAND, bytes((CMD_JUMP_APP, 0xA5)), CMD_JUMP_APP))

    def reset_app_to_boot(self, timeout: float = 2.0) -> None:
        self._discard_rx()
        try:
            self.bus.send(can.Message(arbitration_id=CAN_ID_APP_COMMAND,
                                      is_extended_id=False,
                                      data=bytes((CMD_RESET_BOOT, 0xA5))), timeout=0.5)
        except can.CanError as exc:
            raise BootloaderError(f"CAN 发送失败：{exc}") from exc
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self.bus.recv(timeout=max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 2 and msg.data[0] == CMD_RESET_BOOT):
                if msg.data[1] != 0:
                    raise BootloaderError("App 写入升级标志失败")
                return
        raise BootloaderError("等待 App 写入升级标志应答超时")

    def flash(
        self,
        firmware_path: str | Path,
        progress: Callable[[int, int], None] = lambda done, total: None,
    ) -> None:
        firmware = load_firmware(firmware_path)
        crc = binascii.crc32(firmware) & 0xFFFFFFFF

        self.prepare_update()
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


def run_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("STM32 CAN Bootloader")
    root.resizable(False, False)

    interface_name = tk.StringVar(value="PEAK PCAN")
    channel_var = tk.StringVar(value="PCAN_USBBUS1")
    bitrate_var = tk.StringVar(value="125000")
    firmware_var = tk.StringVar()
    connection_var = tk.StringVar(value="未连接")
    status_var = tk.StringVar(value="请先选择 CAN 硬件并连接")
    progress_var = tk.DoubleVar(value=0)
    events: queue.Queue[tuple[str, object]] = queue.Queue()
    host: CanBootHost | None = None
    busy = False

    outer = ttk.Frame(root, padding=14)
    outer.grid()

    connection_box = ttk.LabelFrame(outer, text="1. CAN 硬件连接", padding=10)
    connection_box.grid(row=0, column=0, sticky="ew")
    ttk.Label(connection_box, text="硬件驱动：").grid(row=0, column=0, sticky="w")
    interface_combo = ttk.Combobox(connection_box, textvariable=interface_name,
                                   values=list(INTERFACES), state="readonly", width=19)
    interface_combo.grid(row=0, column=1, padx=(4, 12))
    ttk.Label(connection_box, text="通道：").grid(row=0, column=2, sticky="w")
    channel_combo = ttk.Combobox(
        connection_box,
        textvariable=channel_var,
        values=[f"PCAN_USBBUS{i}" for i in range(1, 17)],
        width=20,
    )
    channel_combo.grid(row=0, column=3, padx=(4, 12))
    ttk.Label(connection_box, text="波特率：").grid(row=0, column=4, sticky="w")
    bitrate_combo = ttk.Combobox(
        connection_box,
        textvariable=bitrate_var,
        values=("100000", "125000", "250000", "500000", "800000", "1000000"),
        width=10,
    )
    bitrate_combo.grid(row=0, column=5, padx=4)
    connect_button = ttk.Button(connection_box, text="连接")
    connect_button.grid(row=0, column=6, padx=(10, 4))
    connection_label = ttk.Label(connection_box, textvariable=connection_var)
    connection_label.grid(row=1, column=0, columnspan=7, sticky="w", pady=(8, 0))

    firmware_box = ttk.LabelFrame(outer, text="2. 固件烧写", padding=10)
    firmware_box.grid(row=1, column=0, sticky="ew", pady=(12, 0))
    ttk.Label(firmware_box, text="App 固件：").grid(row=0, column=0, sticky="w")
    firmware_entry = ttk.Entry(firmware_box, textvariable=firmware_var, width=65)
    firmware_entry.grid(row=0, column=1, padx=6)

    def choose_firmware() -> None:
        selected = filedialog.askopenfilename(filetypes=[
            ("App 固件", "*.bin *.hex *.ihx"),
            ("BIN 文件", "*.bin"),
            ("Intel HEX", "*.hex *.ihx"),
            ("所有文件", "*.*"),
        ])
        if selected:
            firmware_var.set(selected)
            try:
                size = len(load_firmware(selected))
                status_var.set(f"固件检查通过：{Path(selected).name}，转换后 {size} 字节")
            except Exception as exc:
                status_var.set(f"固件检查失败：{exc}")

    browse_button = ttk.Button(firmware_box, text="浏览", command=choose_firmware)
    browse_button.grid(row=0, column=2)
    progress = ttk.Progressbar(firmware_box, variable=progress_var, maximum=100, length=560)
    progress.grid(row=1, column=0, columnspan=3, pady=12)
    ttk.Label(firmware_box, textvariable=status_var).grid(row=2, column=0, columnspan=3, sticky="w")
    actions = ttk.Frame(firmware_box)
    actions.grid(row=3, column=0, columnspan=3, pady=(12, 0))
    flash_button = ttk.Button(actions, text="升级并运行 App")
    flash_button.pack(side="left", padx=5)
    jump_button = ttk.Button(actions, text="不升级，运行 App")
    jump_button.pack(side="left", padx=5)
    reset_button = ttk.Button(actions, text="App 复位到 Boot")
    reset_button.pack(side="left", padx=5)

    firmware_widgets = (firmware_entry, browse_button, flash_button, jump_button, reset_button)

    def set_firmware_enabled(enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for widget in firmware_widgets:
            widget.configure(state=state)

    set_firmware_enabled(False)

    def interface_changed(_event=None) -> None:
        selected_interface = INTERFACES[interface_name.get()]
        channel_var.set(DEFAULT_CHANNELS[selected_interface])
        if selected_interface == "pcan":
            channel_combo.configure(values=[f"PCAN_USBBUS{i}" for i in range(1, 17)])
        elif selected_interface in ("vector", "kvaser", "canalystii"):
            channel_combo.configure(values=[str(i) for i in range(8)])
        elif selected_interface == "slcan":
            channel_combo.configure(values=[f"COM{i}" for i in range(1, 33)])
        else:
            channel_combo.configure(values=("can0", "can1", "can2", "can3"))

    interface_combo.bind("<<ComboboxSelected>>", interface_changed)

    def connection_worker() -> None:
        try:
            bitrate = int(bitrate_var.get())
            if bitrate <= 0:
                raise ValueError
        except ValueError:
            events.put(("connect_error", "波特率必须是正整数"))
            return
        try:
            new_host = CanBootHost(INTERFACES[interface_name.get()], channel_var.get().strip(), bitrate)
            events.put(("connected", new_host))
        except Exception as exc:
            events.put(("connect_error", str(exc)))

    def connect_or_disconnect() -> None:
        nonlocal host
        if busy:
            return
        if host is not None:
            host.close()
            host = None
            connection_var.set("未连接")
            connect_button.configure(text="连接")
            set_firmware_enabled(False)
            interface_combo.configure(state="readonly")
            channel_combo.configure(state="normal")
            bitrate_combo.configure(state="normal")
            status_var.set("CAN 已断开")
            return
        connection_var.set("正在打开 CAN 硬件…")
        connect_button.configure(state="disabled")
        threading.Thread(target=connection_worker, daemon=True).start()

    connect_button.configure(command=connect_or_disconnect)

    def operation_worker(action: str) -> None:
        assert host is not None
        try:
            if action == "flash":
                host.flash(firmware_var.get(), lambda done, total:
                           events.put(("progress", (done, total))))
                events.put(("done", "刷写及 CRC32 校验完成，已跳转 App"))
            elif action == "jump":
                host.jump_app()
                events.put(("done", "Bootloader 已跳转 App"))
            else:
                host.reset_app_to_boot()
                events.put(("done", "App 已写入升级标志并复位，板子将留在 Boot 升级模式"))
        except Exception as exc:
            events.put(("operation_error", str(exc)))

    def start_operation(action: str) -> None:
        nonlocal busy
        if host is None or busy:
            return
        if action == "flash" and not Path(firmware_var.get()).is_file():
            messagebox.showerror("错误", "请选择有效的 BIN 或 HEX 固件")
            return
        busy = True
        set_firmware_enabled(False)
        connect_button.configure(state="disabled")
        progress_var.set(0)
        status_var.set("处理中…")
        threading.Thread(target=operation_worker, args=(action,), daemon=True).start()

    flash_button.configure(command=lambda: start_operation("flash"))
    jump_button.configure(command=lambda: start_operation("jump"))
    reset_button.configure(command=lambda: start_operation("reset"))

    def finish_operation() -> None:
        nonlocal busy
        busy = False
        set_firmware_enabled(host is not None)
        connect_button.configure(state="normal")

    def poll_events() -> None:
        nonlocal host
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "connected":
                    host = value  # type: ignore[assignment]
                    connection_var.set(
                        f"连接成功：{interface_name.get()} / {channel_var.get()} / {bitrate_var.get()} bit/s"
                    )
                    connect_button.configure(text="断开", state="normal")
                    interface_combo.configure(state="disabled")
                    channel_combo.configure(state="disabled")
                    bitrate_combo.configure(state="disabled")
                    set_firmware_enabled(True)
                    if bitrate_var.get() != "125000":
                        status_var.set(
                            "CAN 已连接；注意：当前仓库 Boot/App 固件固定为 125000 bit/s"
                        )
                    else:
                        status_var.set("CAN 硬件已连接，可以选择固件或发送模式命令")
                elif kind == "connect_error":
                    connection_var.set("连接失败")
                    connect_button.configure(state="normal")
                    messagebox.showerror("CAN 连接失败", str(value))
                elif kind == "progress":
                    done, total = value  # type: ignore[misc]
                    progress_var.set(done * 100 / total)
                    status_var.set(f"正在写入：{done}/{total} 字节（{done * 100 // total}%）")
                elif kind == "done":
                    progress_var.set(100)
                    status_var.set(str(value))
                    finish_operation()
                    messagebox.showinfo("完成", str(value))
                elif kind == "operation_error":
                    status_var.set("操作失败")
                    finish_operation()
                    messagebox.showerror("操作失败", str(value))
        except queue.Empty:
            pass
        root.after(100, poll_events)

    def close_window() -> None:
        nonlocal host
        if busy:
            if not messagebox.askyesno("确认", "当前操作尚未完成，确定关闭吗？"):
                return
        if host is not None:
            host.close()
            host = None
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close_window)
    root.after(100, poll_events)
    root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser(description="STM32 CAN Bootloader 上位机")
    parser.add_argument("action", nargs="?", choices=("gui", "flash", "jump", "reset"), default="gui")
    parser.add_argument("firmware", nargs="?", help=".bin/.hex/.ihx 固件路径")
    parser.add_argument("--interface", default="pcan", help="python-can 接口，例如 pcan/vector/kvaser")
    parser.add_argument("--channel", default="PCAN_USBBUS1")
    parser.add_argument("--bitrate", type=int, default=125000)
    args = parser.parse_args()
    if args.action == "gui":
        run_gui()
        return

    host = CanBootHost(args.interface, args.channel, args.bitrate)
    try:
        if args.action == "flash":
            if not args.firmware:
                parser.error("flash 操作需要 BIN 或 HEX 文件路径")
            host.flash(args.firmware, lambda done, total:
                       print(f"\r{done}/{total}", end="", flush=True))
            print("\n刷写完成，已跳转 App")
        elif args.action == "jump":
            host.jump_app()
        else:
            host.reset_app_to_boot()
    finally:
        host.close()


if __name__ == "__main__":
    main()
