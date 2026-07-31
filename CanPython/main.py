"""STM32F103 CAN Bootloader 上位机，支持 BIN 和 Intel HEX。"""

from __future__ import annotations

import argparse
import binascii
import hashlib
import hmac
import queue
import struct
import threading
import time
from pathlib import Path
from typing import Callable

import can

APP_A_ADDRESS = 0x08008000
APP_B_ADDRESS = 0x08013000
APP_ADDRESSES = (APP_A_ADDRESS, APP_B_ADDRESS)
APP_MAX_SIZE = 0xB000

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
CMD_ABORT = 0x13
CMD_INFO = 0x04
CMD_PROGRESS = 0x14
CMD_SEC_NONCE = 0x15
CMD_AUTH_TAG = 0x16

STATUS_TEXT = {
    0x00: "成功",
    0x01: "未知命令",
    0x02: "当前状态不允许",
    0x03: "固件或数据长度错误",
    0x04: "Flash 擦写失败",
    0x05: "数据帧序号错误",
    0x06: "CRC32 校验失败",
    0x07: "App 向量表无效",
    0x08: "HMAC-SHA256 认证失败",
    0x09: "安全升级参数错误",
}

DEFAULT_KEY_PATH = Path(__file__).with_name("firmware_key.hex")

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


def load_firmware_key(path_value: str | Path) -> tuple[bytes, bytes]:
    """读取48字节密钥：前16字节AES，后32字节HMAC。"""
    path = Path(path_value)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise BootloaderError(f"无法读取密钥文件：{exc}") from exc
    if len(raw) != 48:
        try:
            raw = bytes.fromhex(raw.decode("ascii"))
        except (UnicodeError, ValueError) as exc:
            raise BootloaderError("密钥必须是48字节二进制或96位十六进制") from exc
    if len(raw) != 48:
        raise BootloaderError(f"密钥必须为48字节，当前为{len(raw)}字节")
    return raw[:16], raw[16:]


def _gf_mul(a: int, b: int) -> int:
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = ((a << 1) ^ (0x11B if a & 0x80 else 0)) & 0xFF
        b >>= 1
    return result


def _gf_pow(value: int, power: int) -> int:
    result = 1
    while power:
        if power & 1:
            result = _gf_mul(result, value)
        value = _gf_mul(value, value)
        power >>= 1
    return result


def _rotl8(value: int, count: int) -> int:
    return ((value << count) | (value >> (8 - count))) & 0xFF


AES_SBOX = tuple(
    (lambda inverse: inverse ^ _rotl8(inverse, 1) ^ _rotl8(inverse, 2) ^
     _rotl8(inverse, 3) ^ _rotl8(inverse, 4) ^ 0x63)(
        _gf_pow(value, 254) if value else 0
    )
    for value in range(256)
)


def _aes_round_keys(key: bytes) -> list[bytes]:
    if len(key) != 16:
        raise BootloaderError("AES-128密钥长度必须为16字节")
    expanded = bytearray(key)
    rcon = 1
    while len(expanded) < 176:
        temp = bytearray(expanded[-4:])
        if len(expanded) % 16 == 0:
            temp = bytearray((AES_SBOX[temp[1]], AES_SBOX[temp[2]],
                              AES_SBOX[temp[3]], AES_SBOX[temp[0]]))
            temp[0] ^= rcon
            rcon = _gf_mul(rcon, 2)
        for value in temp:
            expanded.append(expanded[-16] ^ value)
    return [bytes(expanded[offset:offset + 16]) for offset in range(0, 176, 16)]


def _aes_encrypt_block(block: bytes, round_keys: list[bytes]) -> bytes:
    state = bytearray(a ^ b for a, b in zip(block, round_keys[0]))
    for round_number in range(1, 11):
        state = bytearray(AES_SBOX[value] for value in state)
        state = bytearray((state[0], state[5], state[10], state[15],
                           state[4], state[9], state[14], state[3],
                           state[8], state[13], state[2], state[7],
                           state[12], state[1], state[6], state[11]))
        if round_number != 10:
            for column in range(4):
                index = column * 4
                a0, a1, a2, a3 = state[index:index + 4]
                state[index:index + 4] = bytes((
                    _gf_mul(a0, 2) ^ _gf_mul(a1, 3) ^ a2 ^ a3,
                    a0 ^ _gf_mul(a1, 2) ^ _gf_mul(a2, 3) ^ a3,
                    a0 ^ a1 ^ _gf_mul(a2, 2) ^ _gf_mul(a3, 3),
                    _gf_mul(a0, 3) ^ a1 ^ a2 ^ _gf_mul(a3, 2),
                ))
        state = bytearray(a ^ b for a, b in zip(state, round_keys[round_number]))
    return bytes(state)


def aes128_ctr(data: bytes, key: bytes, nonce: bytes) -> bytes:
    if len(nonce) != 16:
        raise BootloaderError("AES-CTR Nonce必须为16字节")
    round_keys = _aes_round_keys(key)
    counter = int.from_bytes(nonce, "big")
    output = bytearray(len(data))
    for offset in range(0, len(data), 16):
        stream = _aes_encrypt_block(counter.to_bytes(16, "big"), round_keys)
        block = data[offset:offset + 16]
        output[offset:offset + len(block)] = bytes(a ^ b for a, b in zip(block, stream))
        counter = (counter + 1) & ((1 << 128) - 1)
    return bytes(output)


def make_secure_image(firmware: bytes, target_address: int,
                      aes_key: bytes, hmac_key: bytes) -> tuple[bytes, bytes, bytes, int]:
    crc = binascii.crc32(firmware) & 0xFFFFFFFF
    identity = struct.pack("<II", len(firmware), crc) + firmware
    nonce = hmac.new(hmac_key, b"CANFW1-NONCE" + identity, hashlib.sha256).digest()[:16]
    ciphertext = aes128_ctr(firmware, aes_key, nonce)
    metadata = struct.pack("<III", target_address, len(firmware), crc) + nonce
    tag = hmac.new(hmac_key, b"CANFW1" + metadata + ciphertext,
                   hashlib.sha256).digest()
    return ciphertext, nonce, tag, crc


def load_intel_hex(path: Path, target_address: int | None = None) -> bytes:
    """将 A/B 槽 Intel HEX 转换为从槽起始地址开始的字节流。"""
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
    image_base = target_address
    if image_base is None:
        image_base = next((base for base in APP_ADDRESSES
                           if first >= base and last < base + APP_MAX_SIZE), None)
    if image_base not in APP_ADDRESSES:
        raise BootloaderError("HEX 不属于 App A 或 App B 地址范围")
    app_end = image_base + APP_MAX_SIZE
    if first < image_base or last >= app_end:
        raise BootloaderError(
            f"HEX 数据范围 0x{first:08X}..0x{last:08X} 超出 App 区 "
            f"0x{image_base:08X}..0x{app_end - 1:08X}"
        )
    if any((image_base + index) not in memory for index in range(8)):
        raise BootloaderError(f"HEX 在 0x{image_base:08X} 起始位置缺少完整 App 向量表")

    # 地址空洞按擦除态 0xFF 填充，保证写入地址与 HEX 绝对地址一致。
    return bytes(memory.get(address, 0xFF) for address in range(image_base, last + 1))


def load_firmware(path_value: str | Path, target_address: int | None = None) -> bytes:
    path = Path(path_value)
    suffix = path.suffix.lower()
    if suffix == ".bin":
        try:
            firmware = path.read_bytes()
        except OSError as exc:
            raise BootloaderError(f"无法读取 BIN 文件：{exc}") from exc
    elif suffix in (".hex", ".ihx"):
        firmware = load_intel_hex(path, target_address)
    else:
        raise BootloaderError("固件格式必须是 .bin、.hex 或 .ihx")
    if not 8 <= len(firmware) <= APP_MAX_SIZE:
        raise BootloaderError(f"固件大小必须为 8..45056 字节，当前为 {len(firmware)}")
    reset_handler = struct.unpack_from("<I", firmware, 4)[0] & ~1
    linked_base = next((base for base in APP_ADDRESSES
                        if base <= reset_handler < base + APP_MAX_SIZE), None)
    if linked_base is None:
        raise BootloaderError(f"固件复位入口 0x{reset_handler:08X} 不属于 App A/B")
    if target_address is not None and linked_base != target_address:
        target_name = "A" if target_address == APP_A_ADDRESS else "B"
        actual_name = "A" if linked_base == APP_A_ADDRESS else "B"
        raise BootloaderError(
            f"当前应升级 App {target_name}，但所选固件链接为 App {actual_name}；请换文件"
        )
    return firmware


class CanBootHost:
    def __init__(self, interface: str, channel: str, bitrate: int):
        try:
            self.bus = can.Bus(
                interface=interface,
                channel=channel,
                bitrate=bitrate,
                can_filters=[
                    {"can_id": CAN_ID_RESPONSE, "can_mask": 0x7FF, "extended": False},
                    {"can_id": CAN_ID_APP_RESPONSE, "can_mask": 0x7FF, "extended": False},
                ],
            )
        except Exception as exc:
            raise BootloaderError(f"打开 CAN 硬件失败：{exc}") from exc

    def close(self) -> None:
        self.bus.shutdown()

    def _recv(self, timeout: float):
        try:
            return self.bus.recv(timeout=timeout)
        except can.CanError as exc:
            message = str(exc).lower()
            if "queue" in message and ("late" in message or "overrun" in message):
                # PCAN reports a receive queue overrun together with otherwise
                # valid traffic.  Drop stale frames and let request retry.
                return None
            raise BootloaderError(f"CAN 接收失败：{exc}") from exc

    def _discard_rx(self) -> None:
        while self._recv(timeout=0) is not None:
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
                msg = self._recv(timeout=max(0.0, deadline - time.monotonic()))
                if msg and msg.arbitration_id == CAN_ID_RESPONSE and len(msg.data) == 8:
                    command, status, sequence, value = struct.unpack("<BBHI", bytes(msg.data))
                    if command == expected_command:
                        return status, sequence, value
        raise BootloaderError(
            f"等待命令 0x{expected_command:02X} 应答超时；请检查 STM32 模式、通道和波特率"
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
        """兼容 STM32 当前处于 Boot 或 App 两种状态。"""
        try:
            # 先短暂探测 App。App 应答表示升级标志已经可靠写入，
            # 随后给 MCU 足够时间完成复位和 Boot 初始化。
            self.reset_app_to_boot(timeout=0.7)
            time.sleep(0.35)
        except BootloaderError:
            # App 没有应答通常表示 STM32 已经在 Boot，继续发送升级选择命令。
            pass
        self.enter_update()

    def jump_app(self) -> bool:
        """进入 App；返回 True 表示调用前已经处于 App 模式。"""
        if self.detect_current_slot(timeout=0.25).startswith("App 模式"):
            return True
        self._discard_rx()
        self._check(CMD_JUMP_APP, self._request(
            CAN_ID_COMMAND, bytes((CMD_JUMP_APP, 0xA5)), CMD_JUMP_APP))
        return False

    def get_target_address(self) -> int:
        _, target = self._check(CMD_INFO, self._request(
            CAN_ID_COMMAND, bytes((CMD_INFO,)), CMD_INFO))
        if target not in APP_ADDRESSES:
            raise BootloaderError(f"Bootloader 返回非法目标地址 0x{target:08X}")
        return target

    def get_progress(self) -> tuple[int, int]:
        """返回 Bootloader 的（下一个包号，已写字节数）。"""
        return self._check(CMD_PROGRESS, self._request(
            CAN_ID_COMMAND, bytes((CMD_PROGRESS,)), CMD_PROGRESS,
            timeout=0.5, retries=1))

    def _send_secure_blob(self, command: int, blob: bytes) -> bool:
        for offset in range(0, len(blob), 6):
            chunk = blob[offset:offset + 6]
            reply = self._request(CAN_ID_COMMAND,
                                  bytes((command, offset)) + chunk,
                                  command, timeout=1.0, retries=3)
            if reply[0] == 0x09:
                return False
            sequence, _ = self._check(command, reply)
            if sequence != offset:
                raise BootloaderError(f"安全参数分片偏移错误：{sequence} != {offset}")
        return True

    def send_security_metadata(self, nonce: bytes, tag: bytes) -> None:
        """发送安全元数据；旧的不同固件续传任务会被明确取消后重试。"""
        for attempt in range(2):
            if (self._send_secure_blob(CMD_SEC_NONCE, nonce) and
                    self._send_secure_blob(CMD_AUTH_TAG, tag)):
                return
            if attempt:
                break
            self._check(CMD_ABORT, self._request(
                CAN_ID_COMMAND, bytes((CMD_ABORT,)), CMD_ABORT,
                timeout=1.0, retries=2))
        raise BootloaderError("无法发送安全升级参数")

    def detect_current_slot(self, timeout: float = 0.5) -> str:
        self._discard_rx()
        self.bus.send(can.Message(arbitration_id=CAN_ID_COMMAND,
                                  is_extended_id=False, data=bytes((CMD_INFO,))))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(max(0.0, deadline - time.monotonic()))
            if msg and msg.arbitration_id == CAN_ID_RESPONSE and len(msg.data) == 8:
                command, status, slot, _ = struct.unpack("<BBHI", bytes(msg.data))
                if command == CMD_INFO and status == 0 and slot in (0, 1):
                    return f"Boot 模式，当前活动 App {'A' if slot == 0 else 'B'}"

        self._discard_rx()
        self.bus.send(can.Message(arbitration_id=CAN_ID_APP_COMMAND,
                                  is_extended_id=False, data=bytes((CMD_INFO,))))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 3 and msg.data[0] == CMD_INFO and
                    msg.data[1] == 0 and msg.data[2] in (0, 1)):
                return f"App 模式，当前运行 App {'A' if msg.data[2] == 0 else 'B'}"
        return "未识别（请检查 STM32、通道和波特率）"

    def reset_app_to_boot(self, timeout: float = 2.0) -> bool:
        """请求 App 复位到 Boot；返回 True 表示调用前已经处于 Boot。"""
        if self.detect_current_slot(timeout=0.25).startswith("Boot 模式"):
            return True
        self._discard_rx()
        try:
            self.bus.send(can.Message(arbitration_id=CAN_ID_APP_COMMAND,
                                      is_extended_id=False,
                                      data=bytes((CMD_RESET_BOOT, 0xA5))), timeout=0.5)
        except can.CanError as exc:
            raise BootloaderError(f"CAN 发送失败：{exc}") from exc
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(timeout=max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 2 and msg.data[0] == CMD_RESET_BOOT):
                if msg.data[1] != 0:
                    raise BootloaderError("App 写入升级标志失败")
                return False
        raise BootloaderError("等待 App 写入升级标志应答超时")

    def flash(
        self,
        firmware_path: str | Path,
        key_path: str | Path = DEFAULT_KEY_PATH,
        progress: Callable[[int, int], None] = lambda done, total: None,
    ) -> None:
        self.prepare_update()
        target_address = self.get_target_address()
        firmware = load_firmware(firmware_path, target_address)
        aes_key, hmac_key = load_firmware_key(key_path)
        ciphertext, nonce, tag, crc = make_secure_image(
            firmware, target_address, aes_key, hmac_key)
        self.send_security_metadata(nonce, tag)
        # Explicitly query progress after reconnect.  START below remains the
        # authoritative image identity check because it also carries size/CRC.
        try:
            self.get_progress()
        except BootloaderError:
            pass
        start = bytes((CMD_START,)) + struct.pack("<HI", len(firmware), crc)
        resume_sequence, written = self._check(CMD_START, self._request(
            CAN_ID_COMMAND, start, CMD_START, timeout=8.0, retries=2))
        if written > len(firmware) or resume_sequence != (written + 3) // 4:
            raise BootloaderError(
                f"Bootloader 断点无效：下一个包={resume_sequence}，已写字节={written}"
            )
        progress(written, len(firmware))

        for sequence, offset in enumerate(range(written, len(firmware), 4),
                                          start=resume_sequence):
            chunk = ciphertext[offset:offset + 4]
            payload = struct.pack("<BHB", CMD_DATA, sequence, len(chunk)) + chunk
            status, ack_sequence, written = self._request(
                CAN_ID_DATA, payload, CMD_DATA, timeout=1.0, retries=4)
            self._check(CMD_DATA, (status, ack_sequence, written))
            if ack_sequence != sequence or written != offset + len(chunk):
                raise BootloaderError("Bootloader 返回的序号或已写字节数不匹配")
            progress(written, len(firmware))

        self._check(CMD_FINISH, self._request(
            CAN_ID_COMMAND, bytes((CMD_FINISH,)), CMD_FINISH, timeout=8.0))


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
    key_var = tk.StringVar(value=str(DEFAULT_KEY_PATH))
    connection_var = tk.StringVar(value="未连接")
    current_slot_var = tk.StringVar(value="当前模式/App：未知")
    status_var = tk.StringVar(value="请先选择 CAN 硬件并连接")
    progress_var = tk.DoubleVar(value=0)
    events: queue.Queue[tuple[str, object]] = queue.Queue()
    host: CanBootHost | None = None
    busy = False
    probe_running = False
    next_probe_at = 0.0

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
    ttk.Label(connection_box, textvariable=current_slot_var).grid(
        row=2, column=0, columnspan=7, sticky="w", pady=(4, 0)
    )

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

    def choose_key() -> None:
        selected = filedialog.askopenfilename(filetypes=[
            ("固件密钥", "*.hex *.bin *.key"), ("所有文件", "*.*")])
        if selected:
            key_var.set(selected)
            try:
                load_firmware_key(selected)
                status_var.set("48字节AES/HMAC密钥检查通过")
            except Exception as exc:
                status_var.set(f"密钥检查失败：{exc}")

    ttk.Label(firmware_box, text="安全密钥：").grid(row=1, column=0, sticky="w")
    key_entry = ttk.Entry(firmware_box, textvariable=key_var, width=65)
    key_entry.grid(row=1, column=1, padx=6, pady=(6, 0))
    key_button = ttk.Button(firmware_box, text="浏览", command=choose_key)
    key_button.grid(row=1, column=2, pady=(6, 0))
    progress = ttk.Progressbar(firmware_box, variable=progress_var, maximum=100, length=560)
    progress.grid(row=2, column=0, columnspan=3, pady=12)
    ttk.Label(firmware_box, textvariable=status_var).grid(row=3, column=0, columnspan=3, sticky="w")
    actions = ttk.Frame(firmware_box)
    actions.grid(row=4, column=0, columnspan=3, pady=(12, 0))
    flash_button = ttk.Button(actions, text="升级并运行 App")
    flash_button.pack(side="left", padx=5)
    jump_button = ttk.Button(actions, text="不升级，运行 App")
    jump_button.pack(side="left", padx=5)
    reset_button = ttk.Button(actions, text="App 复位到 Boot")
    reset_button.pack(side="left", padx=5)

    firmware_widgets = (firmware_entry, browse_button, key_entry, key_button,
                        flash_button, jump_button, reset_button)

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
            mode = new_host.detect_current_slot()
            events.put(("connected", (new_host, mode)))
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
            current_slot_var.set("当前模式/App：未知")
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
        # A status query that started just before the button click must finish
        # before the upgrade command starts reading from the same CAN queue.
        while probe_running:
            time.sleep(0.02)
        try:
            if action == "flash":
                host.flash(firmware_var.get(), key_var.get(), lambda done, total:
                           events.put(("progress", (done, total))))
                time.sleep(0.2)
                events.put(("done", ("AES解密、HMAC、CRC32及向量表校验完成，已直接跳转 App",
                                     host.detect_current_slot())))
            elif action == "jump":
                already_running = host.jump_app()
                time.sleep(0.2)
                message = ("STM32 已处于 App 运行状态" if already_running
                           else "Bootloader 已跳转 App")
                events.put(("done", (message, host.detect_current_slot())))
            else:
                already_in_boot = host.reset_app_to_boot()
                time.sleep(0.2)
                message = ("STM32 当前已是 Boot 模式" if already_in_boot else
                           "App 已写入升级标志并复位，STM32 将留在 Boot 升级模式")
                events.put(("done", (message,
                                     host.detect_current_slot())))
        except Exception as exc:
            events.put(("operation_error", str(exc)))

    def start_operation(action: str) -> None:
        nonlocal busy
        if host is None or busy:
            return
        if action == "flash" and not Path(firmware_var.get()).is_file():
            messagebox.showerror("错误", "请选择有效的 BIN 或 HEX 固件")
            return
        if action == "flash" and not Path(key_var.get()).is_file():
            messagebox.showerror("错误", "请选择有效的48字节安全密钥文件")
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

    def probe_worker() -> None:
        nonlocal probe_running
        try:
            if host is not None:
                detected = host.detect_current_slot(timeout=0.25)
                events.put(("mode_update", detected))
        except Exception as exc:
            events.put(("mode_update", f"状态查询失败：{exc}"))
        finally:
            probe_running = False

    def poll_events() -> None:
        nonlocal host, probe_running, next_probe_at
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "connected":
                    host, detected_mode = value  # type: ignore[misc]
                    current_slot_var.set(f"当前模式/App：{detected_mode}")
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
                    done_packets = (done + 3) // 4
                    total_packets = (total + 3) // 4
                    status_var.set(
                        f"正在写入：包 {done_packets}/{total_packets}，"
                        f"字节 {done}/{total}（{done * 100 // total}%）"
                    )
                elif kind == "done":
                    message, detected_mode = value  # type: ignore[misc]
                    progress_var.set(100)
                    status_var.set(str(message))
                    current_slot_var.set(f"当前模式/App：{detected_mode}")
                    finish_operation()
                    messagebox.showinfo("完成", str(message))
                elif kind == "operation_error":
                    status_var.set("操作失败")
                    finish_operation()
                    messagebox.showerror("操作失败", str(value))
                elif kind == "mode_update":
                    current_slot_var.set(f"当前模式/App：{value}")
        except queue.Empty:
            pass
        now = time.monotonic()
        if host is not None and not busy and not probe_running and now >= next_probe_at:
            probe_running = True
            next_probe_at = now + 1.0
            threading.Thread(target=probe_worker, daemon=True).start()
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
    parser.add_argument("--key", default=str(DEFAULT_KEY_PATH), help="48字节AES/HMAC密钥文件")
    args = parser.parse_args()
    if args.action == "gui":
        run_gui()
        return

    host = CanBootHost(args.interface, args.channel, args.bitrate)
    try:
        if args.action == "flash":
            if not args.firmware:
                parser.error("flash 操作需要 BIN 或 HEX 文件路径")
            host.flash(args.firmware, args.key, lambda done, total:
                       print(f"\r{done}/{total}", end="", flush=True))
            print("\n安全刷写及HMAC校验完成，已跳转 App")
        elif args.action == "jump":
            host.jump_app()
        else:
            host.reset_app_to_boot()
    finally:
        host.close()


if __name__ == "__main__":
    main()
