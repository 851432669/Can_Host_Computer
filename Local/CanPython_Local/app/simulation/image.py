"""模拟下载端：真实解析 CAN 分包，检查密文、HMAC 和整包 CRC。"""
import binascii
import hashlib
import hmac
import struct

from ..domain.protocol import (
    APP_PRIMARY_ADDRESS, APP_SECONDARY_ADDRESS, APP_MAX_SIZE,
    APP_VERSION_DESCRIPTOR_MAGIC, APP_VERSION_DESCRIPTOR_TRAILER,
    CMD_SEC_NONCE,
)
from ..firmware_tools.codec import aes128_ctr
from ..security.firmware_keys import get_firmware_keys


class ImageDownload:
    """设备模型调用的下载组件；每 1 KB 提交数据，最终校验后提供 App 版本。"""

    def __init__(self, state: dict, store) -> None:
        """恢复已提交密文；部分未提交数据只保留在本进程内存中。"""
        self.state, self.store = state, store
        self.cipher = bytearray.fromhex(state.get("cipher", ""))
        self.nonce = bytearray.fromhex(state.get("nonce", "")) or bytearray(16)
        self.tag = bytearray.fromhex(state.get("tag", "")) or bytearray(32)

    def metadata(self, command: int, offset: int, data: bytes) -> tuple:
        """处理真实安全参数分片；不同任务返回安全参数错误，交由上位机终止旧任务。"""
        destination = self.nonce if command == CMD_SEC_NONCE else self.tag
        if offset + len(data) > len(destination):
            return 3, offset, 0
        if self.state["active"] and destination[offset:offset + len(data)] != data:
            return 9, offset, 0
        destination[offset:offset + len(data)] = data
        return 0, offset, 0

    def start(self, size: int, crc: int) -> tuple:
        """同一任务保留断点，新任务清空目标镜像；不修改当前运行版本。"""
        if not 8 <= size <= APP_MAX_SIZE:
            return 3, 0, size
        if not (self.state["active"] and self.state["size"] == size and self.state["crc"] == crc):
            self.cipher.clear()
            self.state.update(size=size, crc=crc, active=True,
                              nonce=self.nonce.hex(), tag=self.tag.hex(), cipher="",
                              backup=None, image_state=3)
            self.store.save(self.state)
        return 0, (len(self.cipher) + 3) // 4, len(self.cipher)

    def data(self, sequence: int, data: bytes) -> tuple:
        """检查序号、允许上一包重复应答；完整块或最后一包才落盘提交。"""
        expected = (len(self.cipher) + 3) // 4
        if not self.state["active"]:
            return 2, expected, len(self.cipher)
        if expected and sequence == expected - 1:
            return 0, sequence, len(self.cipher)
        if sequence != expected:
            return 5, expected, len(self.cipher)
        if not 1 <= len(data) <= 4 or len(self.cipher) + len(data) > self.state["size"]:
            return 3, expected, len(self.cipher)
        self.cipher.extend(data)
        if len(self.cipher) % 1024 == 0 or len(self.cipher) == self.state["size"]:
            self.state["cipher"] = self.cipher.hex()
            self.store.save(self.state)
        return 0, sequence, len(self.cipher)

    def abort(self) -> None:
        """终止旧任务并清空下载记录；由设备的 ABORT 命令路由调用。"""
        self.cipher.clear()
        self.nonce, self.tag = bytearray(16), bytearray(32)
        self.state.update(active=False, size=0, crc=0, cipher="", nonce="", tag="")
        self.store.save(self.state)

    def validate(self, scenario: str) -> tuple[int, int]:
        """使用实际 AES/HMAC 算法检查下载数据，场景故障只在指定阶段注入。"""
        if not self.state["active"] or len(self.cipher) != self.state["size"]:
            return 2, 0
        aes_key, hmac_key = get_firmware_keys()
        metadata = struct.pack("<III", APP_SECONDARY_ADDRESS, len(self.cipher),
                               self.state["crc"]) + bytes(self.nonce)
        tag = hmac.new(hmac_key, b"CANFW1" + metadata + self.cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, self.tag) or scenario == "安全认证失败":
            return 8, 0
        plaintext = aes128_ctr(bytes(self.cipher), aes_key, bytes(self.nonce))
        if binascii.crc32(plaintext) & 0xFFFFFFFF != self.state["crc"] or scenario == "CRC校验失败":
            return 6, 0
        reset = struct.unpack_from("<I", plaintext, 4)[0] & ~1
        if not APP_PRIMARY_ADDRESS <= reset < APP_PRIMARY_ADDRESS + APP_MAX_SIZE:
            return 7, 0
        for offset in range(0, len(plaintext) - 15, 4):
            magic, version, inverse, trailer = struct.unpack_from("<IIII", plaintext, offset)
            if (magic == APP_VERSION_DESCRIPTOR_MAGIC and inverse == (~version & 0xFFFFFFFF)
                    and trailer == APP_VERSION_DESCRIPTOR_TRAILER):
                return 0, version
        return 7, 0
