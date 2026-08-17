"""CAN Bootloader 升级业务服务。

实现命令应答、模式识别、A/B切换、断点续传和安全烧写。硬件创建由 canbus
层负责，固件解析和密码算法由 firmware_tools 层负责。
"""

from __future__ import annotations

import struct
import time
from pathlib import Path
from typing import Callable

from ..canbus.transport import CanTransport
from ..domain.protocol import (
    APP_ADDRESSES, CAN_ID_APP_COMMAND, CAN_ID_APP_RESPONSE, CAN_ID_COMMAND,
    CAN_ID_DATA, CAN_ID_RESPONSE, CMD_ABORT, CMD_AUTH_TAG, CMD_DATA,
    CMD_DEVICE_INFO, CMD_ENTER_UPDATE, CMD_FINISH, CMD_INFO, CMD_JUMP_APP,
    CMD_PROGRESS, CMD_RESET_BOOT, CMD_ROLLBACK, CMD_SEC_NONCE, CMD_START,
    DEFAULT_KEY_PATH, STATUS_TEXT, BootloaderError,
)
from ..firmware_tools import load_firmware, load_firmware_key, make_secure_image
from ..domain.version import format_version_code


class CanBootHost:
    """上位机侧 CAN 升级协议同步实现。

    GUI 在工作线程中调用这些阻塞方法。同一实例同一时间只允许一个请求等待
    应答，避免多个操作竞争并误取对方的 CAN 响应。
    """

    def __init__(self, interface: str, channel: str, bitrate: int):
        """初始化 CanBootHost，保存依赖并建立默认状态。"""
        self.transport = CanTransport(interface, channel, bitrate)
        self.bus = self.transport.bus

    def close(self) -> None:
        """释放当前对象持有的连接和运行资源。"""
        self.transport.close()

    def _recv(self, timeout: float):
        """执行recv内部辅助逻辑。"""
        return self.transport.recv(timeout)

    def _discard_rx(self) -> None:
        """清理discard rx相关数据或处理结果。"""
        self.transport.discard_rx()

    def _request(self, arbitration_id: int, payload: bytes,
                 expected_command: int, timeout: float = 2.0,
                 retries: int = 3,
                 response_id: int = CAN_ID_RESPONSE) -> tuple[int, int, int]:
        """发送云端 API 请求并统一处理网络及业务错误。"""
        return self.transport.request(
            arbitration_id, payload, expected_command, timeout, retries, response_id)

    @staticmethod
    def _check(command: int, reply: tuple[int, int, int]) -> tuple[int, int]:
        """校验check相关数据或处理结果。"""
        status, sequence, value = reply
        if status:
            detail = STATUS_TEXT.get(status, f"未知状态 0x{status:02X}")
            raise BootloaderError(
                f"命令 0x{command:02X} 失败：{detail}，状态码=0x{status:02X}，"
                f"序号={sequence}，值=0x{value:08X}"
            )
        return sequence, value

    def enter_update(self, timeout: float = 2.0, retries: int = 3) -> None:
        """请求设备从 App 进入 Boot 升级模式。"""
        self._discard_rx()
        self._check(CMD_ENTER_UPDATE, self._request(
            CAN_ID_COMMAND, bytes((CMD_ENTER_UPDATE, 0xA5)), CMD_ENTER_UPDATE,
            timeout=timeout, retries=retries))

    def prepare_update(self) -> None:
        """兼容 STM32 当前处于 Boot 或 App 两种状态。"""
        try:
            self.reset_app_to_boot(timeout=0.7)
            time.sleep(0.35)
        except BootloaderError:
            # App无应答通常表示STM32已经处于Boot，继续发送升级选择命令。
            pass
        self.enter_update()

    def jump_app(self) -> bool:
        """进入App；返回True表示调用前已经处于App模式。"""
        if self.detect_current_slot(timeout=0.25).startswith("App 模式"):
            return True
        self._discard_rx()
        self._check(CMD_JUMP_APP, self._request(
            CAN_ID_COMMAND, bytes((CMD_JUMP_APP, 0xA5)), CMD_JUMP_APP))
        return False

    def rollback_app(self) -> str:
        """切换到另一个合法App槽位，并返回切换后的槽位名称。"""
        mode = self.detect_current_slot(timeout=0.25)
        if not mode.startswith("Boot 模式"):
            self.reset_app_to_boot(timeout=0.7)
            time.sleep(0.35)
        self._discard_rx()
        sequence, _ = self._check(CMD_ROLLBACK, self._request(
            CAN_ID_COMMAND, bytes((CMD_ROLLBACK, 0xA5)), CMD_ROLLBACK,
            timeout=2.0, retries=3))
        if sequence not in (0, 1):
            raise BootloaderError(f"Bootloader返回非法切换槽位：{sequence}")
        return "A" if sequence == 0 else "B"

    def get_target_address(self) -> int:
        """查询本次升级应写入的非活动 App 分区地址。"""
        _, target = self._check(CMD_INFO, self._request(
            CAN_ID_COMMAND, bytes((CMD_INFO,)), CMD_INFO))
        if target not in APP_ADDRESSES:
            raise BootloaderError(f"Bootloader 返回非法目标地址 0x{target:08X}")
        return target

    def get_progress(self) -> tuple[int, int]:
        """返回Bootloader的（下一个包号，已写字节数）。"""
        return self._check(CMD_PROGRESS, self._request(
            CAN_ID_COMMAND, bytes((CMD_PROGRESS,)), CMD_PROGRESS,
            timeout=0.5, retries=1))

    def _device_info_part(self, request_id: int, part: int,
                          timeout: float = 0.5) -> int:
        """执行device info part内部辅助逻辑。"""
        response_id = (CAN_ID_RESPONSE if request_id == CAN_ID_COMMAND
                       else CAN_ID_APP_RESPONSE)
        self._discard_rx()
        reply = self._request(
            request_id, bytes((CMD_DEVICE_INFO, part)), CMD_DEVICE_INFO,
            response_id=response_id, timeout=timeout, retries=2)
        sequence, value = self._check(CMD_DEVICE_INFO, reply)
        if sequence != part:
            raise BootloaderError(f"设备信息分片错误：{sequence} != {part}")
        return value

    def get_device_info(self, mode_hint: str = "") -> dict[str, object]:
        """读取UID、Flash、硬件版本、Boot版本及当前App版本。"""
        if mode_hint.startswith("App 模式"):
            first = self._device_info_part(CAN_ID_APP_COMMAND, 0)
            request_id = CAN_ID_APP_COMMAND
            source = "App"
        else:
            try:
                first = self._device_info_part(CAN_ID_COMMAND, 0)
                request_id = CAN_ID_COMMAND
                source = "Boot"
            except BootloaderError:
                first = self._device_info_part(CAN_ID_APP_COMMAND, 0)
                request_id = CAN_ID_APP_COMMAND
                source = "App"
        uid = b"".join(
            self._device_info_part(request_id, part).to_bytes(4, "little")
            for part in (1, 2, 3)
        ).hex().upper()
        app_version = self._device_info_part(request_id, 4)
        boot_version = (self._device_info_part(request_id, 5)
                        if request_id == CAN_ID_COMMAND else 0)
        return {
            "source": source,
            "protocol_version": first & 0xFF,
            "hardware_major": (first >> 8) & 0xFF,
            "hardware_minor": (first >> 16) & 0xFF,
            "flash_kb": (first >> 24) & 0xFF,
            "uid": uid,
            "app_version_code": app_version,
            "boot_version_code": boot_version,
        }

    def _send_secure_blob(self, command: int, blob: bytes) -> bool:
        """将安全参数按每帧6字节分片发送。"""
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
        """发送Nonce/HMAC；不同固件的旧续传任务会被取消后重试。"""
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
        """先探测Boot，再探测App，返回界面可直接显示的模式文字。"""
        self._discard_rx()
        self.transport.send(CAN_ID_COMMAND, bytes((CMD_INFO,)))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(max(0.0, deadline - time.monotonic()))
            if msg and msg.arbitration_id == CAN_ID_RESPONSE and len(msg.data) == 8:
                command, status, slot, _ = struct.unpack("<BBHI", bytes(msg.data))
                if command == CMD_INFO and status == 0 and slot in (0, 1):
                    result = f"Boot 模式，当前活动 App {'A' if slot == 0 else 'B'}"
                    try:
                        version_code = self._device_info_part(
                            CAN_ID_COMMAND, 4, timeout=timeout)
                        result += (f"，版本 {format_version_code(version_code)}" if version_code else
                                   "，版本未知（固件无版本描述符）")
                    except BootloaderError:
                        result += "，版本未知（旧版Boot协议）"
                    return result

        self._discard_rx()
        self.transport.send(CAN_ID_APP_COMMAND, bytes((CMD_INFO,)))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 3 and msg.data[0] == CMD_INFO and
                    msg.data[1] == 0 and msg.data[2] in (0, 1)):
                slot_name = "A" if msg.data[2] == 0 else "B"
                if len(msg.data) >= 8 and msg.data[3] == 1:
                    version_code = int.from_bytes(msg.data[4:8], "little")
                    return (f"App 模式，当前运行 App {slot_name}，"
                            f"版本 {format_version_code(version_code)}")
                return f"App 模式，当前运行 App {slot_name}，版本未知（旧版协议）"
        return "未识别（请检查 STM32、通道和波特率）"

    def reset_app_to_boot(self, timeout: float = 2.0) -> bool:
        """请求App复位到Boot；返回True表示调用前已经处于Boot。"""
        if self.detect_current_slot(timeout=0.25).startswith("Boot 模式"):
            return True
        self._discard_rx()
        self.transport.send(CAN_ID_APP_COMMAND, bytes((CMD_RESET_BOOT, 0xA5)))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(timeout=max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 2 and msg.data[0] == CMD_RESET_BOOT):
                if msg.data[1] != 0:
                    raise BootloaderError("App 写入升级标志失败")
                return False
        raise BootloaderError("等待 App 写入升级标志应答超时")

    def flash(self, firmware_path: str | Path,
              key_path: str | Path = DEFAULT_KEY_PATH,
              progress: Callable[[int, int], None] = lambda done, total: None
              ) -> None:
        """安全烧写非活动槽位，并从Boot返回的断点继续传输。"""
        self.prepare_update()
        target_address = self.get_target_address()
        firmware = load_firmware(firmware_path, target_address)
        aes_key, hmac_key = load_firmware_key(key_path)
        ciphertext, nonce, tag, crc = make_secure_image(
            firmware, target_address, aes_key, hmac_key)
        self.send_security_metadata(nonce, tag)
        try:
            self.get_progress()
        except BootloaderError:
            pass
        start = bytes((CMD_START,)) + struct.pack("<HI", len(firmware), crc)
        resume_sequence, written = self._check(CMD_START, self._request(
            CAN_ID_COMMAND, start, CMD_START, timeout=8.0, retries=2))
        if written > len(firmware) or resume_sequence != (written + 3) // 4:
            raise BootloaderError(
                f"Bootloader断点无效：下一个包={resume_sequence}，已写字节={written}")
        progress(written, len(firmware))

        for sequence, offset in enumerate(range(written, len(firmware), 4),
                                          start=resume_sequence):
            chunk = ciphertext[offset:offset + 4]
            payload = struct.pack("<BHB", CMD_DATA, sequence, len(chunk)) + chunk
            status, ack_sequence, written = self._request(
                CAN_ID_DATA, payload, CMD_DATA, timeout=1.0, retries=4)
            self._check(CMD_DATA, (status, ack_sequence, written))
            if ack_sequence != sequence or written != offset + len(chunk):
                raise BootloaderError("Bootloader返回的序号或已写字节数不匹配")
            progress(written, len(firmware))

        self._check(CMD_FINISH, self._request(
            CAN_ID_COMMAND, bytes((CMD_FINISH,)), CMD_FINISH, timeout=8.0))
