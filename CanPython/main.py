"""STM32F103 CAN Bootloader 上位机，支持 BIN 和 Intel HEX。"""

from __future__ import annotations

import argparse
import binascii
import hashlib
import hmac
import json
import queue
import struct
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

import can

APP_A_ADDRESS = 0x08008000
APP_B_ADDRESS = 0x08013000
APP_ADDRESSES = (APP_A_ADDRESS, APP_B_ADDRESS)
APP_MAX_SIZE = 0xB000
APP_VERSION_DESCRIPTOR_MAGIC = 0x31565041
APP_VERSION_DESCRIPTOR_TRAILER = 0xC35AA53C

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
CMD_DEVICE_INFO = 0x05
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


class ServerApiError(RuntimeError):
    pass


class UpgradeServerClient:
    """Small stdlib-only client; credentials and tokens remain in memory."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.access_token = ""
        self.refresh_token = ""

    def _request(self, method: str, path: str, payload: dict | None = None,
                 authenticated: bool = True, allow_refresh: bool = True,
                 timeout: float = 5.0) -> object:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if authenticated:
            if not self.access_token:
                raise ServerApiError("尚未登录升级服务器")
            headers["Authorization"] = f"Bearer {self.access_token}"
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if (exc.code == 401 and authenticated and allow_refresh and
                    self.refresh_token):
                self._refresh_access_token()
                return self._request(method, path, payload, authenticated, False, timeout)
            if exc.code >= 500:
                raise ServerApiError(
                    "服务器断开连接（服务异常或数据库不可用）"
                ) from exc
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("detail", str(exc))
            except Exception:
                detail = str(exc)
            raise ServerApiError(f"服务器返回HTTP {exc.code}：{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServerApiError(f"无法连接升级服务器：{exc}") from exc
        try:
            return json.loads(body.decode("utf-8")) if body else None
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ServerApiError("服务器返回了无效JSON") from exc

    def _refresh_access_token(self) -> None:
        reply = self._request("POST", "/api/auth/refresh", {
            "refresh_token": self.refresh_token,
        }, authenticated=False, allow_refresh=False)
        if not isinstance(reply, dict):
            self.logout()
            raise ServerApiError("刷新Token响应格式错误")
        self.access_token = str(reply.get("access_token", ""))
        self.refresh_token = str(reply.get("refresh_token", ""))
        if not self.access_token or not self.refresh_token:
            self.logout()
            raise ServerApiError("登录已过期，请重新登录")

    def login(self, username: str, password: str) -> None:
        reply = self._request("POST", "/api/auth/login", {
            "username": username, "password": password,
            "machine_public_id": None,
        }, authenticated=False)
        if not isinstance(reply, dict):
            raise ServerApiError("登录响应格式错误")
        self.access_token = str(reply.get("access_token", ""))
        self.refresh_token = str(reply.get("refresh_token", ""))
        if not self.access_token or not self.refresh_token:
            self.logout()
            raise ServerApiError("登录响应缺少Token")

    def check_health(self) -> None:
        reply = self._request("GET", "/health", authenticated=False)
        if not isinstance(reply, dict) or reply.get("status") != "ok":
            raise ServerApiError("升级服务器健康检查失败")

    def request_auth_code(self, purpose: str, email: str,
                          username: str | None = None) -> str | None:
        reply = self._request("POST", "/api/auth/code", {
            "purpose": purpose, "email": email, "username": username,
        }, authenticated=False, timeout=300.0 if purpose == "RESET" else 5.0)
        if not isinstance(reply, dict):
            raise ServerApiError("验证码响应格式错误")
        value = reply.get("development_code")
        return str(value) if value else None

    def register(self, username: str, email: str, display_name: str,
                 password: str, verification_code: str) -> None:
        self._request("POST", "/api/auth/register", {
            "username": username, "email": email, "display_name": display_name,
            "password": password, "verification_code": verification_code,
        }, authenticated=False)

    def reset_password(self, username: str, email: str, new_password: str,
                       verification_code: str) -> None:
        self._request("POST", "/api/auth/reset-password", {
            "username": username, "email": email,
            "new_password": new_password,
            "verification_code": verification_code,
        }, authenticated=False, timeout=300.0)

    def logout(self) -> None:
        self.access_token = ""
        self.refresh_token = ""

    def current_user(self) -> dict:
        value = self._request("GET", "/api/auth/me")
        if not isinstance(value, dict):
            raise ServerApiError("账号信息格式错误")
        return value

    def load_catalog(self) -> tuple[list[dict], list[dict], list[dict]]:
        products = self._request("GET", "/api/products")
        devices = self._request("GET", "/api/devices")
        firmware = self._request("GET", "/api/firmware")
        if not all(isinstance(item, list) for item in (products, devices, firmware)):
            raise ServerApiError("产品、设备或固件列表格式错误")
        return products, devices, firmware

    def create_flash_record(self, payload: dict) -> str:
        reply = self._request("POST", "/api/flash-records", payload)
        if not isinstance(reply, dict) or not reply.get("public_id"):
            raise ServerApiError("服务器未返回有效的烧录记录编号")
        return str(reply["public_id"])

    def finish_flash_record(self, public_id: str, payload: dict) -> None:
        reply = self._request(
            "POST", f"/api/flash-records/{public_id}/finish", payload
        )
        if not isinstance(reply, dict) or reply.get("public_id") != public_id:
            raise ServerApiError("服务器未确认烧录记录结果")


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


def firmware_trace_metadata(path_value: str | Path) -> dict[str, object]:
    """Read the normalized image and produce immutable trace information."""
    path = Path(path_value)
    firmware = load_firmware(path)
    version_code: int | None = None
    for offset in range(0, len(firmware) - 15, 4):
        magic, version, inverse, trailer = struct.unpack_from("<IIII", firmware, offset)
        if (magic == APP_VERSION_DESCRIPTOR_MAGIC and
                inverse == ((~version) & 0xFFFFFFFF) and
                trailer == APP_VERSION_DESCRIPTOR_TRAILER):
            version_code = version
            break
    file_format = path.suffix.lstrip(".").upper()
    return {
        "firmware_file_name": path.name,
        "firmware_file_format": file_format,
        "firmware_file_size": len(firmware),
        "firmware_sha256": hashlib.sha256(firmware).hexdigest(),
        "firmware_crc32": binascii.crc32(firmware) & 0xFFFFFFFF,
        "firmware_app_version_code": version_code,
    }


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
        response_id: int = CAN_ID_RESPONSE,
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
                if msg and msg.arbitration_id == response_id and len(msg.data) == 8:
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

    def _device_info_part(self, request_id: int, part: int,
                          timeout: float = 0.5) -> int:
        response_id = (CAN_ID_RESPONSE if request_id == CAN_ID_COMMAND
                       else CAN_ID_APP_RESPONSE)
        self._discard_rx()
        reply = self._request(
            request_id, bytes((CMD_DEVICE_INFO, part)), CMD_DEVICE_INFO,
            response_id=response_id, timeout=timeout, retries=2,
        )
        sequence, value = self._check(CMD_DEVICE_INFO, reply)
        if sequence != part:
            raise BootloaderError(f"设备信息分片错误：{sequence} != {part}")
        return value

    def get_device_info(self, mode_hint: str = "") -> dict[str, object]:
        """读取 UID、Flash、硬件版本、Boot版本及当前App版本。"""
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
                    result = f"Boot 模式，当前活动 App {'A' if slot == 0 else 'B'}"
                    try:
                        version_code = self._device_info_part(
                            CAN_ID_COMMAND, 4, timeout=timeout
                        )
                        if version_code:
                            result += f"，版本 code={version_code}"
                        else:
                            result += "，版本未知（固件无版本描述符）"
                    except BootloaderError:
                        result += "，版本未知（旧版Boot协议）"
                    return result

        self._discard_rx()
        self.bus.send(can.Message(arbitration_id=CAN_ID_APP_COMMAND,
                                  is_extended_id=False, data=bytes((CMD_INFO,))))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._recv(max(0.0, deadline - time.monotonic()))
            if (msg and msg.arbitration_id == CAN_ID_APP_RESPONSE and
                    len(msg.data) >= 3 and msg.data[0] == CMD_INFO and
                    msg.data[1] == 0 and msg.data[2] in (0, 1)):
                slot_name = 'A' if msg.data[2] == 0 else 'B'
                if len(msg.data) >= 8 and msg.data[3] == 1:
                    version_code = int.from_bytes(msg.data[4:8], "little")
                    return (f"App 模式，当前运行 App {slot_name}，"
                            f"版本 code={version_code}")
                return f"App 模式，当前运行 App {slot_name}，版本未知（旧版协议）"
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

    server_url_var = tk.StringVar(value="http://127.0.0.1:8000")
    username_var = tk.StringVar(value="admin")
    password_var = tk.StringVar()
    auth_status_var = tk.StringVar(value="请输入服务器、账号和密码")
    register_username_var = tk.StringVar()
    register_email_var = tk.StringVar()
    register_display_name_var = tk.StringVar()
    register_password_var = tk.StringVar()
    register_confirm_var = tk.StringVar()
    register_code_var = tk.StringVar()
    reset_username_var = tk.StringVar()
    reset_email_var = tk.StringVar()
    reset_password_var = tk.StringVar()
    reset_confirm_var = tk.StringVar()
    reset_code_var = tk.StringVar()
    login_status_var = tk.StringVar(value="升级服务器：未登录")
    product_var = tk.StringVar()
    device_var = tk.StringVar()
    firmware_version_var = tk.StringVar()
    interface_name = tk.StringVar(value="PEAK PCAN")
    channel_var = tk.StringVar(value="PCAN_USBBUS1")
    bitrate_var = tk.StringVar(value="125000")
    firmware_var = tk.StringVar()
    key_var = tk.StringVar(value=str(DEFAULT_KEY_PATH))
    connection_var = tk.StringVar(value="未连接")
    current_slot_var = tk.StringVar(value="当前模式/App：未知")
    hardware_info_var = tk.StringVar(value="STM32硬件信息：未知")
    status_var = tk.StringVar(value="请先选择 CAN 硬件并连接")
    progress_var = tk.DoubleVar(value=0)
    events: queue.Queue[tuple[str, object]] = queue.Queue()
    host: CanBootHost | None = None
    server_client: UpgradeServerClient | None = None
    catalog_products: list[dict] = []
    catalog_devices: list[dict] = []
    catalog_firmware: list[dict] = []
    busy = False
    probe_running = False
    next_probe_at = 0.0
    last_detected_mode = ""
    connected_device_info: dict[str, object] = {}

    auth_frame = ttk.Frame(root, padding=24)
    auth_frame.grid()
    ttk.Label(auth_frame, text="STM32 CAN 安全升级平台",
              font=("Microsoft YaHei UI", 16, "bold")).grid(
                  row=0, column=0, pady=(0, 18))
    auth_pages = ttk.Frame(auth_frame)
    auth_pages.grid(row=1, column=0)

    login_page = ttk.LabelFrame(auth_pages, text="账号登录", padding=18)
    register_page = ttk.LabelFrame(auth_pages, text="注册账号", padding=18)
    reset_page = ttk.LabelFrame(auth_pages, text="忘记密码 / 修改密码", padding=18)
    auth_page_map = {"login": login_page, "register": register_page, "reset": reset_page}

    def show_auth_page(name: str) -> None:
        for page in auth_page_map.values():
            page.grid_remove()
        auth_page_map[name].grid(row=0, column=0, sticky="nsew")
        auth_status_var.set({
            "login": "请输入服务器、账号和密码",
            "register": "注册信息将实时写入在线数据库",
            "reset": "验证码通过后将修改密码并撤销旧会话",
        }[name])

    ttk.Label(login_page, text="服务器：").grid(row=0, column=0, sticky="e", pady=5)
    server_entry = ttk.Entry(login_page, textvariable=server_url_var, width=34)
    server_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=5)
    ttk.Label(login_page, text="账号：").grid(row=1, column=0, sticky="e", pady=5)
    username_entry = ttk.Entry(login_page, textvariable=username_var, width=25)
    username_entry.grid(row=1, column=1, columnspan=2, sticky="ew", pady=5)
    ttk.Label(login_page, text="密码：").grid(row=2, column=0, sticky="e", pady=5)
    password_entry = ttk.Entry(login_page, textvariable=password_var, show="●", width=25)
    password_entry.grid(row=2, column=1, columnspan=2, sticky="ew", pady=5)
    login_button = ttk.Button(login_page, text="登录")
    login_button.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(12, 6))
    open_register_button = ttk.Button(login_page, text="注册账号")
    open_register_button.grid(row=4, column=0, columnspan=2, sticky="ew", padx=(0, 4))
    open_reset_button = ttk.Button(login_page, text="忘记密码")
    open_reset_button.grid(row=4, column=2, sticky="ew", padx=(4, 0))
    ttk.Label(login_page, textvariable=auth_status_var, foreground="#555555").grid(
        row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))

    ttk.Label(register_page, text="服务器：").grid(row=0, column=0, sticky="e", pady=4)
    ttk.Entry(register_page, textvariable=server_url_var, width=32).grid(
        row=0, column=1, columnspan=2, sticky="ew", pady=4)
    register_fields = (
        ("账号：", register_username_var, False),
        ("邮箱：", register_email_var, False),
        ("显示名称：", register_display_name_var, False),
        ("密码：", register_password_var, True),
        ("确认密码：", register_confirm_var, True),
        ("验证码：", register_code_var, False),
    )
    for row, (label, variable, secret) in enumerate(register_fields, start=1):
        ttk.Label(register_page, text=label).grid(row=row, column=0, sticky="e", pady=4)
        ttk.Entry(register_page, textvariable=variable, show="●" if secret else "",
                  width=24).grid(row=row, column=1, columnspan=2, sticky="ew", pady=4)
    register_code_button = ttk.Button(register_page, text="获取邮箱验证码")
    register_code_button.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(10, 4))
    register_submit_button = ttk.Button(register_page, text="提交注册")
    register_submit_button.grid(row=8, column=0, columnspan=3, sticky="ew", pady=4)
    register_back_button = ttk.Button(register_page, text="返回登录")
    register_back_button.grid(row=9, column=0, columnspan=3, sticky="ew", pady=4)
    ttk.Label(register_page, textvariable=auth_status_var, foreground="#555555").grid(
        row=10, column=0, columnspan=3, sticky="w", pady=(8, 0))

    ttk.Label(reset_page, text="服务器：").grid(row=0, column=0, sticky="e", pady=4)
    ttk.Entry(reset_page, textvariable=server_url_var, width=32).grid(
        row=0, column=1, columnspan=2, sticky="ew", pady=4)
    reset_fields = (
        ("账号：", reset_username_var, False),
        ("注册邮箱：", reset_email_var, False),
        ("新密码：", reset_password_var, True),
        ("确认新密码：", reset_confirm_var, True),
        ("验证码：", reset_code_var, False),
    )
    for row, (label, variable, secret) in enumerate(reset_fields, start=1):
        ttk.Label(reset_page, text=label).grid(row=row, column=0, sticky="e", pady=4)
        ttk.Entry(reset_page, textvariable=variable, show="●" if secret else "",
                  width=24).grid(row=row, column=1, columnspan=2, sticky="ew", pady=4)
    reset_code_button = ttk.Button(reset_page, text="获取邮箱验证码")
    reset_code_button.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 4))
    reset_submit_button = ttk.Button(reset_page, text="修改密码")
    reset_submit_button.grid(row=7, column=0, columnspan=3, sticky="ew", pady=4)
    reset_back_button = ttk.Button(reset_page, text="返回登录")
    reset_back_button.grid(row=8, column=0, columnspan=3, sticky="ew", pady=4)
    ttk.Label(reset_page, textvariable=auth_status_var, foreground="#555555").grid(
        row=9, column=0, columnspan=3, sticky="w", pady=(8, 0))
    show_auth_page("login")

    outer = ttk.Frame(root, padding=14)

    server_box = ttk.LabelFrame(outer, text="1. 当前账号", padding=10)
    server_box.grid(row=0, column=0, sticky="ew")
    ttk.Label(server_box, textvariable=login_status_var).grid(
        row=0, column=0, sticky="w", padx=(0, 20))
    ttk.Label(server_box, textvariable=server_url_var).grid(
        row=0, column=1, sticky="w", padx=(0, 20))
    logout_button = ttk.Button(server_box, text="退出", state="disabled")
    logout_button.grid(row=0, column=3, padx=4)
    refresh_catalog_button = ttk.Button(server_box, text="刷新列表", state="disabled")
    refresh_catalog_button.grid(row=0, column=2, padx=4)

    catalog_box = ttk.LabelFrame(outer, text="2. 产品、设备与固件", padding=10)
    catalog_box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
    ttk.Label(catalog_box, text="产品：").grid(row=0, column=0, sticky="w")
    product_combo = ttk.Combobox(catalog_box, textvariable=product_var,
                                 state="disabled", width=27)
    product_combo.grid(row=0, column=1, padx=(4, 12))
    ttk.Label(catalog_box, text="设备：").grid(row=0, column=2, sticky="w")
    device_combo = ttk.Combobox(catalog_box, textvariable=device_var,
                                state="disabled", width=30)
    device_combo.grid(row=0, column=3, padx=(4, 12))
    ttk.Label(catalog_box, text="固件版本：").grid(row=0, column=4, sticky="w")
    firmware_version_combo = ttk.Combobox(
        catalog_box, textvariable=firmware_version_var, state="disabled", width=24
    )
    firmware_version_combo.grid(row=0, column=5, padx=4)

    connection_box = ttk.LabelFrame(outer, text="3. CAN 硬件连接", padding=10)
    connection_box.grid(row=2, column=0, sticky="ew", pady=(10, 0))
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
    ttk.Label(connection_box, textvariable=hardware_info_var).grid(
        row=3, column=0, columnspan=7, sticky="w", pady=(4, 0)
    )

    firmware_box = ttk.LabelFrame(outer, text="4. 固件烧写", padding=10)
    firmware_box.grid(row=3, column=0, sticky="ew", pady=(12, 0))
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
    connect_button.configure(state="disabled")

    def product_label(item: dict) -> str:
        return f"{item.get('product_code', '?')} - {item.get('product_name', '?')}"

    def selected_product_id() -> int | None:
        selected = product_var.get()
        for item in catalog_products:
            if product_label(item) == selected:
                try:
                    return int(item["id"])
                except (KeyError, TypeError, ValueError):
                    return None
        return None

    def selected_firmware_record() -> dict | None:
        selected = firmware_version_var.get()
        for item in catalog_firmware:
            label = (f"{item.get('version_name', '?')} | "
                     f"code={item.get('version_code', '?')} | "
                     f"{item.get('status', '?')}")
            if label == selected:
                return item
        return None

    def update_dependent_catalog(_event=None) -> None:
        product_id = selected_product_id()
        devices = [item for item in catalog_devices if item.get("product_id") == product_id]
        versions = [item for item in catalog_firmware if item.get("product_id") == product_id]
        device_values = [device_label(item) for item in devices]
        firmware_values = [
            f"{item.get('version_name', '?')} | code={item.get('version_code', '?')} | "
            f"{item.get('status', '?')}" for item in versions
        ]
        device_combo.configure(values=device_values)
        firmware_version_combo.configure(values=firmware_values)
        device_var.set(device_values[0] if device_values else "暂无已注册设备")
        firmware_version_var.set(firmware_values[0] if firmware_values else "暂无固件版本")
        if last_detected_mode:
            current_slot_var.set(
                f"当前模式/App：{format_detected_mode(last_detected_mode)}"
            )

    def format_detected_mode(mode: str) -> str:
        """用当前产品的软件版本表补充 STM32 上报的版本名称。"""
        marker = "版本 code="
        if marker not in mode:
            return mode
        code_text = mode.split(marker, 1)[1].split("，", 1)[0].strip()
        try:
            version_code = int(code_text)
        except ValueError:
            return mode
        product_id = selected_product_id()
        for item in catalog_firmware:
            if (item.get("product_id") == product_id and
                    item.get("version_code") == version_code):
                version_name = item.get("version_name") or "未命名版本"
                return mode.replace(
                    f"版本 code={version_code}",
                    f"版本 {version_name}（code={version_code}）",
                    1,
                )
        return mode.replace(
            f"版本 code={version_code}",
            f"版本未登记（code={version_code}）",
            1,
        )

    def device_label(item: dict) -> str:
        return (f"{item.get('serial_number') or item.get('device_uid')} | "
                f"槽{item.get('active_slot', '?')} | {item.get('status', '?')}")

    def apply_device_info(info: dict[str, object]) -> None:
        uid = str(info.get("uid", ""))
        boot_code = int(info.get("boot_version_code", 0) or 0)
        boot_text = ""
        if boot_code:
            boot_text = (f" | Boot V{boot_code // 1000000}."
                         f"{(boot_code // 1000) % 1000}.{boot_code % 1000}")
        summary = (
            f"STM32 UID：{uid.upper()} | "
            f"硬件 V{info.get('hardware_major', '?')}.{info.get('hardware_minor', '?')} | "
            f"Flash {info.get('flash_kb', '?')}KB{boot_text}"
        )
        matched = next((item for item in catalog_devices
                        if str(item.get("device_uid", "")).lower() == uid.lower()), None)
        if matched is None:
            hardware_info_var.set(summary)
            return
        product_id = matched.get("product_id")
        product = next((item for item in catalog_products
                        if item.get("id") == product_id), None)
        if product is not None:
            product_var.set(product_label(product))
            update_dependent_catalog()
        device_var.set(device_label(matched))
        hardware_info_var.set(summary)

    def show_detected_mode(mode: str) -> None:
        nonlocal last_detected_mode
        last_detected_mode = mode
        current_slot_var.set(f"当前模式/App：{format_detected_mode(mode)}")

    product_combo.bind("<<ComboboxSelected>>", update_dependent_catalog)

    def apply_catalog(products: list[dict], devices: list[dict], firmware: list[dict]) -> None:
        nonlocal catalog_products, catalog_devices, catalog_firmware
        catalog_products = products
        catalog_devices = devices
        catalog_firmware = firmware
        product_values = [product_label(item) for item in products]
        product_combo.configure(values=product_values, state="readonly")
        device_combo.configure(state="readonly")
        firmware_version_combo.configure(state="readonly")
        product_var.set(product_values[0] if product_values else "暂无产品")
        update_dependent_catalog()

    def login_worker() -> None:
        try:
            client = UpgradeServerClient(server_url_var.get().strip())
            client.check_health()
            client.login(username_var.get().strip(), password_var.get())
            user_info = client.current_user()
            products, devices, firmware = client.load_catalog()
            events.put(("server_login_ok", (client, user_info, products, devices, firmware)))
        except Exception as exc:
            events.put(("server_login_error", str(exc)))

    def start_login() -> None:
        if server_client is not None:
            return
        if not server_url_var.get().strip() or not username_var.get().strip() or not password_var.get():
            auth_status_var.set("服务器、账号和密码不能为空")
            return
        auth_status_var.set("正在连接服务器并校验账号…")
        login_button.configure(state="disabled")
        server_entry.configure(state="disabled")
        username_entry.configure(state="disabled")
        password_entry.configure(state="disabled")
        threading.Thread(target=login_worker, daemon=True).start()

    def auth_code_worker(purpose: str, username: str, email: str) -> None:
        try:
            client = UpgradeServerClient(server_url_var.get().strip())
            client.check_health()
            code = client.request_auth_code(purpose, email, username or None)
            events.put(("auth_code_ok", (purpose, code)))
        except Exception as exc:
            events.put(("auth_action_error", (purpose, str(exc))))

    def start_auth_code(purpose: str) -> None:
        if purpose == "REGISTER":
            username = register_username_var.get().strip()
            email = register_email_var.get().strip()
            button = register_code_button
        else:
            username = reset_username_var.get().strip()
            email = reset_email_var.get().strip()
            button = reset_code_button
        if not server_url_var.get().strip() or not username or "@" not in email:
            auth_status_var.set("请先填写服务器、账号和有效邮箱")
            return
        button.configure(state="disabled")
        auth_status_var.set("正在连接服务器并申请验证码…")
        threading.Thread(target=auth_code_worker,
                         args=(purpose, username, email), daemon=True).start()

    def register_worker() -> None:
        try:
            client = UpgradeServerClient(server_url_var.get().strip())
            client.check_health()
            client.register(
                register_username_var.get().strip(), register_email_var.get().strip(),
                register_display_name_var.get().strip(), register_password_var.get(),
                register_code_var.get().strip(),
            )
            events.put(("register_ok", None))
        except Exception as exc:
            events.put(("auth_action_error", ("REGISTER_SUBMIT", str(exc))))

    def start_register() -> None:
        if not all((register_username_var.get().strip(), register_email_var.get().strip(),
                    register_display_name_var.get().strip(), register_password_var.get(),
                    register_confirm_var.get(), register_code_var.get().strip())):
            auth_status_var.set("注册信息必须填写完整")
            return
        if register_password_var.get() != register_confirm_var.get():
            auth_status_var.set("两次输入的密码不一致")
            return
        register_submit_button.configure(state="disabled")
        auth_status_var.set("正在校验验证码并创建账号…")
        threading.Thread(target=register_worker, daemon=True).start()

    def reset_password_worker() -> None:
        try:
            client = UpgradeServerClient(server_url_var.get().strip())
            client.check_health()
            client.reset_password(
                reset_username_var.get().strip(), reset_email_var.get().strip(),
                reset_password_var.get(), reset_code_var.get().strip(),
            )
            events.put(("reset_password_ok", None))
        except Exception as exc:
            events.put(("auth_action_error", ("RESET_SUBMIT", str(exc))))

    def start_reset_password() -> None:
        if not all((reset_username_var.get().strip(), reset_email_var.get().strip(),
                    reset_password_var.get(), reset_confirm_var.get(),
                    reset_code_var.get().strip())):
            auth_status_var.set("密码重置信息必须填写完整")
            return
        if reset_password_var.get() != reset_confirm_var.get():
            auth_status_var.set("两次输入的新密码不一致")
            return
        reset_submit_button.configure(state="disabled")
        auth_status_var.set("正在校验验证码并修改密码…")
        threading.Thread(target=reset_password_worker, daemon=True).start()

    def refresh_catalog_worker() -> None:
        try:
            if server_client is None:
                return
            events.put(("catalog_ok", server_client.load_catalog()))
        except Exception as exc:
            events.put(("catalog_error", str(exc)))

    def start_catalog_refresh() -> None:
        if server_client is None:
            return
        refresh_catalog_button.configure(state="disabled")
        threading.Thread(target=refresh_catalog_worker, daemon=True).start()

    def logout_server() -> None:
        nonlocal server_client
        if busy:
            return
        if host is not None:
            messagebox.showinfo("请先断开CAN", "退出账号前请先断开CAN硬件连接")
            return
        if server_client is not None:
            server_client.logout()
        server_client = None
        password_var.set("")
        login_status_var.set("升级服务器：未登录")
        product_var.set("")
        device_var.set("")
        firmware_version_var.set("")
        product_combo.configure(values=(), state="disabled")
        device_combo.configure(values=(), state="disabled")
        firmware_version_combo.configure(values=(), state="disabled")
        server_entry.configure(state="normal")
        username_entry.configure(state="normal")
        password_entry.configure(state="normal")
        login_button.configure(state="normal")
        logout_button.configure(state="disabled")
        refresh_catalog_button.configure(state="disabled")
        connect_button.configure(state="disabled")
        set_firmware_enabled(False)
        outer.grid_remove()
        auth_frame.grid()
        show_auth_page("login")

    login_button.configure(command=start_login)
    open_register_button.configure(command=lambda: show_auth_page("register"))
    open_reset_button.configure(command=lambda: show_auth_page("reset"))
    register_back_button.configure(command=lambda: show_auth_page("login"))
    reset_back_button.configure(command=lambda: show_auth_page("login"))
    register_code_button.configure(command=lambda: start_auth_code("REGISTER"))
    reset_code_button.configure(command=lambda: start_auth_code("RESET"))
    register_submit_button.configure(command=start_register)
    reset_submit_button.configure(command=start_reset_password)
    logout_button.configure(command=logout_server)
    refresh_catalog_button.configure(command=start_catalog_refresh)
    password_entry.bind("<Return>", lambda _event: start_login())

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
            try:
                device_info = new_host.get_device_info(mode)
            except Exception as exc:
                device_info = {"error": str(exc)}
            events.put(("connected", (new_host, mode, device_info)))
        except Exception as exc:
            events.put(("connect_error", str(exc)))

    def connect_or_disconnect() -> None:
        nonlocal host, last_detected_mode, connected_device_info
        if busy or server_client is None:
            return
        if host is not None:
            host.close()
            host = None
            last_detected_mode = ""
            connected_device_info = {}
            connection_var.set("未连接")
            current_slot_var.set("当前模式/App：未知")
            hardware_info_var.set("STM32硬件信息：未知")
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

    def slot_from_mode(mode: str) -> str | None:
        if "App A" in mode:
            return "A"
        if "App B" in mode:
            return "B"
        return None

    def operation_worker(action: str) -> None:
        assert host is not None
        # A status query that started just before the button click must finish
        # before the upgrade command starts reading from the same CAN queue.
        while probe_running:
            time.sleep(0.02)
        trace_id = ""
        flash_succeeded = False
        try:
            if action == "flash":
                assert server_client is not None
                metadata = firmware_trace_metadata(firmware_var.get())
                selected_firmware = selected_firmware_record()
                trace_payload = {
                    "device_uid": str(connected_device_info["uid"]),
                    "can_interface": INTERFACES[interface_name.get()],
                    "can_channel": channel_var.get().strip(),
                    "can_bitrate": int(bitrate_var.get()),
                    "hardware_info": dict(connected_device_info),
                    "source_mode": last_detected_mode or str(
                        connected_device_info.get("source", "unknown")
                    ),
                    "app_version_before": int(
                        connected_device_info.get("app_version_code", 0) or 0
                    ),
                    "firmware_public_id": (selected_firmware.get("public_id")
                                           if selected_firmware else None),
                    "firmware_version_label": (firmware_version_var.get()
                                               if selected_firmware else None),
                    **metadata,
                }
                trace_id = server_client.create_flash_record(trace_payload)
                host.flash(firmware_var.get(), key_var.get(), lambda done, total:
                           events.put(("progress", (done, total))))
                flash_succeeded = True
                time.sleep(0.2)
                detected_mode = host.detect_current_slot()
                try:
                    after_info = host.get_device_info(detected_mode)
                    app_version_after = int(after_info.get("app_version_code", 0) or 0)
                except Exception:
                    app_version_after = metadata.get("firmware_app_version_code")
                server_client.finish_flash_record(trace_id, {
                    "status": "SUCCEEDED",
                    "target_mode": detected_mode,
                    "active_slot": slot_from_mode(detected_mode),
                    "app_version_after": app_version_after,
                    "error_message": None,
                })
                events.put(("done", (
                    "AES解密、HMAC、CRC32及向量表校验完成，已直接跳转 App",
                    detected_mode,
                )))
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
            sync_error = ""
            if action == "flash" and trace_id and not flash_succeeded and server_client:
                try:
                    server_client.finish_flash_record(trace_id, {
                        "status": "FAILED",
                        "target_mode": None,
                        "active_slot": None,
                        "app_version_after": None,
                        "error_message": str(exc),
                    })
                except Exception as report_exc:
                    sync_error = f"；失败记录同步异常：{report_exc}"
            elif action == "flash" and flash_succeeded:
                sync_error = "；STM32烧录已完成，但数据库完成状态同步失败"
            events.put(("operation_error", f"{exc}{sync_error}"))

    def start_operation(action: str) -> None:
        nonlocal busy
        if host is None or server_client is None or busy:
            return
        if action == "flash" and not Path(firmware_var.get()).is_file():
            messagebox.showerror("错误", "请选择有效的 BIN 或 HEX 固件")
            return
        if action == "flash" and not Path(key_var.get()).is_file():
            messagebox.showerror("错误", "请选择有效的48字节安全密钥文件")
            return
        if action == "flash" and not connected_device_info.get("uid"):
            messagebox.showerror(
                "错误", "未读取到STM32 UID和硬件信息，无法建立可追溯烧录记录"
            )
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
        set_firmware_enabled(host is not None and server_client is not None)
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
        nonlocal host, server_client, probe_running, next_probe_at, connected_device_info
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "auth_code_ok":
                    purpose, development_code = value  # type: ignore[misc]
                    if purpose == "REGISTER":
                        register_code_button.configure(state="normal")
                        if development_code:
                            register_code_var.set(development_code)
                    else:
                        reset_code_button.configure(state="normal")
                        if development_code:
                            reset_code_var.set(development_code)
                    if development_code:
                        auth_status_var.set(
                            f"本地开发验证码：{development_code}（10分钟内有效）"
                        )
                    else:
                        auth_status_var.set("验证码已发送到邮箱，10分钟内有效")
                elif kind == "auth_action_error":
                    action, error = value  # type: ignore[misc]
                    register_code_button.configure(state="normal")
                    reset_code_button.configure(state="normal")
                    register_submit_button.configure(state="normal")
                    reset_submit_button.configure(state="normal")
                    auth_status_var.set(str(error))
                    if ("无法连接升级服务器" in str(error) or
                            "服务器断开连接" in str(error)):
                        messagebox.showerror("服务器断开连接", str(error))
                    else:
                        messagebox.showerror("账号操作失败", str(error))
                elif kind == "register_ok":
                    register_submit_button.configure(state="normal")
                    username_var.set(register_username_var.get().strip())
                    register_password_var.set("")
                    register_confirm_var.set("")
                    register_code_var.set("")
                    show_auth_page("login")
                    auth_status_var.set("注册成功，请使用新账号登录")
                    messagebox.showinfo("注册成功", "账号已经同步写入数据库，请登录")
                elif kind == "reset_password_ok":
                    reset_submit_button.configure(state="normal")
                    username_var.set(reset_username_var.get().strip())
                    reset_password_var.set("")
                    reset_confirm_var.set("")
                    reset_code_var.set("")
                    show_auth_page("login")
                    auth_status_var.set("密码修改成功，请使用新密码登录")
                    messagebox.showinfo("密码修改成功", "旧登录会话已失效，请重新登录")
                elif kind == "server_login_ok":
                    client, user_info, products, devices, firmware = value  # type: ignore[misc]
                    server_client = client
                    password_var.set("")
                    display_name = user_info.get("display_name") or user_info.get("username")
                    login_status_var.set(f"升级服务器：已登录，当前账号 {display_name}")
                    apply_catalog(products, devices, firmware)
                    login_button.configure(state="disabled")
                    logout_button.configure(state="normal")
                    refresh_catalog_button.configure(state="normal")
                    connect_button.configure(state="normal")
                    auth_frame.grid_remove()
                    outer.grid()
                elif kind == "server_login_error":
                    login_status_var.set("升级服务器：登录失败")
                    auth_status_var.set(str(value))
                    login_button.configure(state="normal")
                    server_entry.configure(state="normal")
                    username_entry.configure(state="normal")
                    password_entry.configure(state="normal")
                    password_var.set("")
                    title = ("服务器断开连接" if
                             ("无法连接升级服务器" in str(value) or
                              "服务器断开连接" in str(value))
                             else "服务器登录失败")
                    messagebox.showerror(title, str(value))
                elif kind == "catalog_ok":
                    products, devices, firmware = value  # type: ignore[misc]
                    apply_catalog(products, devices, firmware)
                    refresh_catalog_button.configure(state="normal")
                    login_status_var.set("升级服务器：列表刷新完成")
                elif kind == "catalog_error":
                    refresh_catalog_button.configure(state="normal")
                    messagebox.showerror("列表刷新失败", str(value))
                elif kind == "connected":
                    host, detected_mode, device_info = value  # type: ignore[misc]
                    connected_device_info = (dict(device_info)
                                             if "error" not in device_info else {})
                    show_detected_mode(detected_mode)
                    if "error" in device_info:
                        hardware_info_var.set(
                            f"STM32硬件信息：读取失败（{device_info['error']}）"
                        )
                    else:
                        apply_device_info(device_info)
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
                    show_detected_mode(detected_mode)
                    finish_operation()
                    messagebox.showinfo("完成", str(message))
                elif kind == "operation_error":
                    status_var.set("操作失败")
                    finish_operation()
                    messagebox.showerror("操作失败", str(value))
                elif kind == "mode_update":
                    show_detected_mode(str(value))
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
