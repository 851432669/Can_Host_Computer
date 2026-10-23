"""固件安全密钥模块：升级服务、虚拟设备及审计层的统一内部密钥入口。

保留原开发密钥，与 STM32 Boot 的 boot_key.h 一致，不再读取或释放密钥文件。
此模块只管理固件 AES/HMAC 密钥，与账号许可证及服务器签名密钥无关。
代码内置用于消除文件依赖，并不提供抗逆向提取保证；禁止将原文写入日志或数据库。
"""
from __future__ import annotations

import hashlib


_AES_KEY = b"\x92\x39\x3e\x95\xe6\x1e\xa3\x48\xff\xcf\x38\x96\x66\xff\xed\x1c"
_HMAC_KEY = b"\xaa\xcb\x78\x66\x24\x51\x11\xc0\x45\x5c\x86\x35\xee\xf9\x8e\xfa\xb8\x7b\xbf\xba\x87\x4e\xde\xfd\x20\x0f\x6d\x21\x96\x35\x8b\x96"


def get_firmware_keys() -> tuple[bytes, bytes]:
    """向升级服务及虚拟校验端提供 AES-128/HMAC-SHA256 密钥，不执行文件 IO。"""
    return _AES_KEY, _HMAC_KEY


def firmware_key_id() -> str:
    """供审计层记录密钥指纹，保持旧版 SHA256 前 16 位大写格式，不暴露原文。"""
    return hashlib.sha256(_AES_KEY + _HMAC_KEY).hexdigest()[:16].upper()
