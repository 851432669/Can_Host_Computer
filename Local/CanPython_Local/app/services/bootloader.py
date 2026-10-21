"""CAN Bootloader 升级业务服务。

实现命令应答、模式识别、Primary/Secondary回滚、断点续传和安全烧写。硬件创建由canbus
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
    IMAGE_STATE_TEXT, INFO_SWAP_STATE_FLAG, STATUS_TEXT,
    BootloaderError,
)
from ..firmware_tools import (
    firmware_trace_metadata, load_firmware, make_secure_image,
)
from ..security.firmware_keys import get_firmware_keys
from ..domain.version import format_version_code


# 0x17 应答只作“命令已执行”的快速确认。应答因回退中下电而丢失时，
# 改为轮询持久化状态，避免 STM32 已恢复但 GUI 仍阻塞数十秒。
ROLLBACK_RESPONSE_TIMEOUT = 2.0
ROLLBACK_RECOVERY_TIMEOUT = 15.0


class CanBootHost:
    """上位机侧 CAN 升级协议同步实现。

    GUI 在工作线程中调用这些阻塞方法。同一实例同一时间只允许一个请求等待
    应答，避免多个操作竞争并误取对方的 CAN 响应。
    """

    def __init__(self, interface: str, channel: str, bitrate: int):
        """初始化 CanBootHost，保存依赖并建立默认状态。"""
        self.transport = CanTransport(interface, channel, bitrate)
        self.bus = self.transport.bus
        self.trace = None

    def _trace_step(self, name, detail=""):
        """升级业务层向审计层报告真实执行步骤；未启用采集时不改变原协议。"""
        if getattr(self, "trace", None) is not None:
            self.trace.step(name, detail)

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
        """发送 CAN 请求并按命令码等待对应应答，统一处理超时与重试。"""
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
        self._trace_step("查询运行模式")
        if self.detect_current_slot(timeout=0.25).startswith("App 模式"):
            return True
        self._discard_rx()
        self._trace_step("请求运行App")
        self._check(CMD_JUMP_APP, self._request(
            CAN_ID_COMMAND, bytes((CMD_JUMP_APP, 0xA5)), CMD_JUMP_APP))
        return False

    def rollback_app(self) -> str:
        """让Boot把Secondary中的上一正式版本交换回Primary。"""
        self._trace_step("查询回滚前模式")
        mode = self.detect_current_slot(timeout=0.25)
        if not mode.startswith("Boot 模式"):
            self.reset_app_to_boot(timeout=0.7)
            time.sleep(0.35)
        self._discard_rx()
        self._trace_step("请求回滚并交换分区")
        try:
            sequence, _ = self._check(CMD_ROLLBACK, self._request(
                CAN_ID_COMMAND, bytes((CMD_ROLLBACK, 0xA5)), CMD_ROLLBACK,
                timeout=ROLLBACK_RESPONSE_TIMEOUT, retries=1))
        except BootloaderError as exc:
            # 回退包含整片Flash交换，掉电、总线重启或适配器暂时丢帧时，
            # 0x17应答可能已经丢失。持久化状态不会丢失，因此重新轮询可以
            # 判断回退是否已完成，避免把“结果已完成”误报成“命令失败”。
            deadline = time.monotonic() + ROLLBACK_RECOVERY_TIMEOUT
            self._trace_step("回滚恢复检查", "首个应答未收到，查询设备持久化状态")
            recovered = "未识别（等待 STM32 重新上电）"
            while time.monotonic() < deadline:
                recovered = self.detect_current_slot(timeout=0.35)
                if (recovered.startswith("App 模式") and
                        "Primary App" in recovered):
                    if ("可回退" in recovered or "正式版本" in recovered):
                        return "上一版本已在Primary确认运行"
                    if "等待确认" in recovered:
                        # 新Primary已经启动，剩余时间只等待App写入CONFIRM。
                        self._wait_app_confirmation(
                            timeout=max(1.0, deadline - time.monotonic())
                        )
                        return "上一版本已在Primary确认运行"
                time.sleep(0.15)
            raise BootloaderError(
                f"等待命令 0x{CMD_ROLLBACK:02X} 应答超时；最后状态：{recovered}"
            ) from exc
        self._trace_step("等待回滚App确认")
        self._wait_app_confirmation()
        if sequence & INFO_SWAP_STATE_FLAG:
            return "上一版本已在Primary确认运行"
        if sequence in (0, 1):
            return f"旧版App {'A' if sequence == 0 else 'B'}"
        raise BootloaderError(f"Bootloader返回非法回滚状态：{sequence}")

    def get_target_address(self) -> int:
        """查询本次升级的物理下载地址（通常为Secondary）。"""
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
        """读取 UID、Flash、硬件版本及当前 App 版本，不查询 Boot 自身版本。"""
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
        return {
            "source": source,
            "protocol_version": first & 0xFF,
            "hardware_major": (first >> 8) & 0xFF,
            "hardware_minor": (first >> 16) & 0xFF,
            "flash_kb": (first >> 24) & 0xFF,
            "uid": uid,
            "app_version_code": app_version,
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
                if (command == CMD_INFO and status == 0 and
                        (slot & INFO_SWAP_STATE_FLAG)):
                    state = slot & 0xFF
                    result = f"Boot 模式，{IMAGE_STATE_TEXT.get(state, f'未知Swap状态{state}')}"
                    try:
                        version_code = self._device_info_part(
                            CAN_ID_COMMAND, 4, timeout=timeout)
                        result += (f"，版本 {format_version_code(version_code)}" if version_code else
                                   "，版本未知（固件无版本描述符）")
                    except BootloaderError:
                        result += "，版本未知（旧版Boot协议）"
                    return result
                if command == CMD_INFO and status == 0 and slot in (0, 1):
                    return f"Boot 模式，当前活动 App {'A' if slot == 0 else 'B'}，版本未知（旧版Boot协议）"

        self._discard_rx()
        self.transport.send(CAN_ID_APP_COMMAND, bytes((CMD_INFO,)))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 3 and msg.data[0] == CMD_INFO and
                    msg.data[1] == 0):
                if len(msg.data) >= 8 and msg.data[3] >= 2:
                    version_code = int.from_bytes(msg.data[4:8], "little")
                    state_text = IMAGE_STATE_TEXT.get(msg.data[2], "Primary正式版本")
                    return (f"App 模式，当前运行 Primary App（{state_text}），"
                            f"版本 {format_version_code(version_code)}")
                if msg.data[2] in (0, 1):
                    slot_name = "A" if msg.data[2] == 0 else "B"
                    return f"App 模式，当前运行 App {slot_name}，版本未知（旧版协议）"
        return "未识别（请检查 STM32、通道和波特率）"

    def reset_app_to_boot(self, timeout: float = 2.0) -> bool:
        """请求App复位到Boot；返回True表示调用前已经处于Boot。"""
        self._trace_step("查询复位前模式")
        if self.detect_current_slot(timeout=0.25).startswith("Boot 模式"):
            return True
        self._discard_rx()
        self._trace_step("请求App写入升级标志")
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

    def _wait_app_confirmation(self, timeout: float = 10.0,
                               expected_version_code: int | None = None) -> None:
        """等待新Primary App结束TESTING并提交CONFIRM。

        CMD_FINISH只证明下载、认证和Swap成功。协议v2 App上报“可回退”
        （或旧协议的“正式版本”）后，GUI和云端审计才把升级记录为成功。
        """
        deadline = time.monotonic() + timeout
        last_mode = "未识别"
        while time.monotonic() < deadline:
            time.sleep(0.25)
            last_mode = self.detect_current_slot(timeout=0.45)
            # Primary/Secondary Swap 中，Boot 将 CONFIRM 后的状态报告为
            # “可回退”（状态码 4）：这表示新镜像已经正式确认，同时旧镜像
            # 仍保存在 Secondary，可用于回滚。旧版协议仍使用“正式版本”文字。
            if (last_mode.startswith("App 模式") and
                    "Primary App" in last_mode and
                    ("可回退" in last_mode or "正式版本" in last_mode)):
                if expected_version_code is not None:
                    actual = int(self.get_device_info(last_mode).get(
                        "app_version_code", 0
                    ))
                    if actual != expected_version_code:
                        raise BootloaderError(
                            "新App未确认，当前Primary版本与所选固件不一致，"
                            f"期望={format_version_code(expected_version_code)}，"
                            f"实际={format_version_code(actual)}"
                        )
                return
            if (last_mode.startswith("App 模式") and
                    "Primary App" not in last_mode):
                raise BootloaderError(
                    f"新App未确认，Bootloader已回退到旧版本：{last_mode}"
                )
        raise BootloaderError(
            f"新App未在{timeout:.0f}秒内完成CONFIRM，最后状态：{last_mode}"
        )

    def flash(self, firmware_path: str | Path,
              progress: Callable[[int, int], None] = lambda done, total: None
              ) -> None:
        """安全烧写Secondary，并从Boot返回的1 KiB Chunk断点继续。"""
        self._trace_step("检查固件")
        firmware = load_firmware(firmware_path)
        expected_version_code = firmware_trace_metadata(
            firmware_path
        ).get("firmware_app_version_code")
        if expected_version_code is None:
            raise BootloaderError(
                "Primary/Secondary Swap固件缺少App版本描述符，无法确认升级结果"
            )
        aes_key, hmac_key = get_firmware_keys()
        # 本地格式、版本与密钥检查通过后才要求设备进入升级模式。
        self._trace_step("进入Boot")
        self.prepare_update()
        self._trace_step("获取目标分区")
        target_address = self.get_target_address()
        ciphertext, nonce, tag, crc = make_secure_image(
            firmware, target_address, aes_key, hmac_key)
        self._trace_step("下发安全元数据")
        self.send_security_metadata(nonce, tag)
        try:
            self.get_progress()
        except BootloaderError:
            pass
        self._trace_step("协商断点")
        start = bytes((CMD_START,)) + struct.pack("<HI", len(firmware), crc)
        resume_sequence, written = self._check(CMD_START, self._request(
            CAN_ID_COMMAND, start, CMD_START, timeout=8.0, retries=2))
        if written > len(firmware) or resume_sequence != (written + 3) // 4:
            raise BootloaderError(
                f"Bootloader断点无效：下一个包={resume_sequence}，已写字节={written}")
        self._trace_step("传输固件", f"resume_bytes={written}, total_bytes={len(firmware)}")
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

        self._trace_step("完整校验与分区交换", "由Boot执行，是否完成以应答和后续状态为准")
        self._check(CMD_FINISH, self._request(
            CAN_ID_COMMAND, bytes((CMD_FINISH,)), CMD_FINISH, timeout=30.0,
            retries=1))
        self._trace_step("等待App确认")
        self._wait_app_confirmation(expected_version_code=int(expected_version_code))
        self._trace_step("升级完成")
