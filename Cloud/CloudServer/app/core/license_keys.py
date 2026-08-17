"""服务器许可证签名密钥加载。私钥只从受控文件读取。"""

from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from app.core.config import get_settings


@lru_cache
def license_private_key() -> Ed25519PrivateKey:
    """读取服务器许可证签名私钥。"""
    path = Path(get_settings().license_signing_private_key)
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except OSError as exc:
        raise RuntimeError(f"许可证签名私钥不存在：{path}") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise RuntimeError("许可证签名私钥必须为 Ed25519 类型")
    return key


def license_public_key() -> Ed25519PublicKey:
    """从签名私钥导出对应的验证公钥。"""
    return license_private_key().public_key()

