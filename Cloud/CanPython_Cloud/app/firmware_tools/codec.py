"""固件文件、安全加密和校验实现。"""

from __future__ import annotations

import binascii
import hashlib
import hmac
import struct
from pathlib import Path

from ..domain.protocol import (
    APP_ADDRESSES,
    APP_A_ADDRESS,
    APP_B_ADDRESS,
    APP_MAX_SIZE,
    APP_VERSION_DESCRIPTOR_MAGIC,
    APP_VERSION_DESCRIPTOR_TRAILER,
    BootloaderError,
)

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
    """在 AES 使用的 GF(2^8) 有限域中完成两个字节的乘法。"""
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = ((a << 1) ^ (0x11B if a & 0x80 else 0)) & 0xFF
        b >>= 1
    return result


def _gf_pow(value: int, power: int) -> int:
    """执行gf pow内部辅助逻辑。"""
    result = 1
    while power:
        if power & 1:
            result = _gf_mul(result, value)
        value = _gf_mul(value, value)
        power >>= 1
    return result


def _rotl8(value: int, count: int) -> int:
    """执行rotl8内部辅助逻辑。"""
    return ((value << count) | (value >> (8 - count))) & 0xFF


AES_SBOX = tuple(
    (lambda inverse: inverse ^ _rotl8(inverse, 1) ^ _rotl8(inverse, 2) ^
     _rotl8(inverse, 3) ^ _rotl8(inverse, 4) ^ 0x63)(
        _gf_pow(value, 254) if value else 0
    )
    for value in range(256)
)


def _aes_round_keys(key: bytes) -> list[bytes]:
    """把 16 字节 AES-128 密钥扩展为 11 组轮密钥。"""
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
    """执行aes encrypt block内部辅助逻辑。"""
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
    """按照与 Boot 一致的大端 CTR 计数规则加密或解密数据。"""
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
    """生成与 Boot 端格式完全一致的密文和认证元数据。

    确定性 Nonce 使中断后的同一固件能够重新生成相同密文并继续传输。固件内容、
    长度或 CRC 任一变化都会改变 Nonce，进而改变整段密文字节流。
    """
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
    """读取 BIN/HEX，校验向量表，并确认固件链接地址属于指定 A/B 槽位。"""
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
    """读取规范化镜像，并生成不可变的固件追溯信息。"""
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


