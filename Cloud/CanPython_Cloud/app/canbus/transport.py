"""CAN 帧发送、接收和请求应答传输层。"""

from __future__ import annotations

import struct
import time

import can

from ..domain.protocol import CAN_ID_RESPONSE, BootloaderError
from .hardware import open_can_bus


class CanTransport:
    """封装通用CAN收发、清空队列、超时和重试，不解释业务命令。"""

    def __init__(self, interface: str, channel: str, bitrate: int):
        """初始化 CanTransport，保存依赖并建立默认状态。"""
        self.bus = open_can_bus(interface, channel, bitrate)
        self.trace = None

    def close(self) -> None:
        """释放当前对象持有的连接和运行资源。"""
        self.bus.shutdown()

    def recv(self, timeout: float):
        """在指定超时时间内接收一帧 CAN 报文。"""
        try:
            message = self.bus.recv(timeout=timeout)
            if message is not None and self.trace is not None:
                flags = (int(message.is_extended_id) << 1 | int(message.is_error_frame) << 2 |
                         int(message.is_remote_frame) << 3 | int(message.is_fd) << 4 |
                         int(message.bitrate_switch) << 5 | int(message.error_state_indicator) << 6)
                self.trace.frame(message.arbitration_id, message.data, flags, message.dlc)
            return message
        except can.CanError as exc:
            if self.trace is not None:
                self.trace.step("CAN接收异常", str(exc), phase=False)
            message = str(exc).lower()
            if "queue" in message and ("late" in message or "overrun" in message):
                if self.trace is not None:
                    self.trace.mark_incomplete("CAN接收队列溢出，可能缺少报文")
                # PCAN可能同时报告有效通信和队列溢出，丢弃过期帧后由请求重试。
                return None
            raise BootloaderError(f"CAN 接收失败：{exc}") from exc

    def discard_rx(self) -> None:
        """清空当前 CAN 接收缓存中的历史报文。"""
        while self.recv(timeout=0) is not None:
            pass

    def send(self, arbitration_id: int, payload: bytes,
             timeout: float = 0.5) -> None:
        """发送一帧 CAN 报文并返回发送结果。"""
        try:
            self.bus.send(can.Message(arbitration_id=arbitration_id,
                                      is_extended_id=False, data=payload),
                          timeout=timeout)
            if self.trace is not None:
                self.trace.frame(arbitration_id, payload, 1)
        except can.CanError as exc:
            if self.trace is not None:
                self.trace.step("CAN发送失败",
                    f"ID=0x{arbitration_id:X}, DLC={len(payload)}, DATA={payload.hex()}, {exc}", phase=False)
            raise BootloaderError(f"CAN 发送失败：{exc}") from exc

    def request(self, arbitration_id: int, payload: bytes,
                expected_command: int, timeout: float = 2.0,
                retries: int = 3,
                response_id: int = CAN_ID_RESPONSE) -> tuple[int, int, int]:
        """发送命令并等待命令号匹配的8字节标准应答。"""
        for attempt in range(retries):
            if attempt and self.trace is not None:
                self.trace.step("命令重试", f"command=0x{expected_command:02X}, attempt={attempt+1}", phase=False)
            self.send(arbitration_id, payload)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                msg = self.recv(max(0.0, deadline - time.monotonic()))
                if msg and msg.arbitration_id == response_id and len(msg.data) == 8:
                    command, status, sequence, value = struct.unpack(
                        "<BBHI", bytes(msg.data))
                    if command == expected_command:
                        return status, sequence, value
        raise BootloaderError(
            f"等待命令 0x{expected_command:02X} 应答超时；"
            "请检查 STM32 模式、通道和波特率"
        )

