"""原生敏感运算边界：业务层只取得密文、认证结果和指纹，不取得原始密钥。

烧录服务调用 prepare_firmware_image；Virtual CAN 调用 open_firmware_image。
密钥值与 CANFW1 协议保持不变；原生化不承诺抵御同机内存读取或任意代码执行。
"""
import binascii
import hashlib
import hmac
import struct
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from ..domain.protocol import APP_ADDRESSES, APP_MAX_SIZE


def _operate(action, data=b"", address=0, nonce=b"", tag=b"", crc=0):
    """原生内部运算；材料仅在局部创建，任何分支都不返回密钥或轮密钥。"""
    if action not in ("fingerprint", "pack", "unpack"):
        raise ValueError("不支持的固件安全操作")
    aes_key = b'\x929>\x95\xe6\x1e\xa3H\xff\xcf8\x96f\xff\xed\x1c'
    hmac_key = b'\xaa\xcbxf$Q\x11\xc0E\\\x865\xee\xf9\x8e\xfa\xb8{\xbf\xba\x87N\xde\xfd \x0fm!\x965\x8b\x96'
    if action == "fingerprint":
        return hashlib.sha256(aes_key + hmac_key).hexdigest()[:16].upper()
    if action == "pack":
        crc = binascii.crc32(data) & 0xFFFFFFFF
        identity = struct.pack("<II", len(data), crc) + data
        nonce = hmac.new(hmac_key, b"CANFW1-NONCE" + identity, hashlib.sha256).digest()[:16]
        cryptor = Cipher(algorithms.AES(aes_key), modes.CTR(nonce)).encryptor()
        ciphertext = cryptor.update(data) + cryptor.finalize()
        metadata = struct.pack("<III", address, len(data), crc) + nonce
        tag = hmac.new(hmac_key, b"CANFW1" + metadata + ciphertext, hashlib.sha256).digest()
        return ciphertext, nonce, tag, crc
    metadata = struct.pack("<III", address, len(data), crc) + nonce
    expected = hmac.new(hmac_key, b"CANFW1" + metadata + data, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, tag):
        raise ValueError("固件安全认证失败")
    cryptor = Cipher(algorithms.AES(aes_key), modes.CTR(nonce)).decryptor()
    plaintext = cryptor.update(data) + cryptor.finalize()
    if binascii.crc32(plaintext) & 0xFFFFFFFF != crc:
        raise ValueError("固件CRC校验失败")
    return plaintext


def _validate_input(data, target_address):
    """接口先检查类型、容量与合法槽地址，不让不可信长度进入密码学后端。"""
    if not isinstance(data, bytes) or not 8 <= len(data) <= APP_MAX_SIZE:
        raise ValueError("固件数据类型或大小无效")
    if type(target_address) is not int or target_address not in APP_ADDRESSES:
        raise ValueError("固件目标分区地址无效")


def prepare_firmware_image(firmware, target_address):
    """设备服务调用；确定性 nonce/密文兼容既有断点续传，不输出原始材料。"""
    _validate_input(firmware, target_address)
    return _operate("pack", firmware, target_address)


def open_firmware_image(ciphertext, target_address, nonce, tag, crc):
    """Virtual CAN 先认证再解密，并检查 CRC；失败不返回任何明文。"""
    _validate_input(ciphertext, target_address)
    if (not isinstance(nonce, bytes) or len(nonce) != 16
            or not isinstance(tag, bytes) or len(tag) != 32
            or type(crc) is not int or not 0 <= crc <= 0xFFFFFFFF):
        raise ValueError("固件安全元数据无效")
    return _operate("unpack", ciphertext, target_address, nonce, tag, crc)


def firmware_key_id():
    """审计层只记录不可反推出材料的短指纹，沿用历史格式。"""
    return _operate("fingerprint")
