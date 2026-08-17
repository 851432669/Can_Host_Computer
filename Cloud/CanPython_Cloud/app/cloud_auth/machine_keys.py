"""为当前电脑持久化 X25519 私钥并提供稳定机器标识。"""

import hashlib
import platform
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)

from .paths import cloud_auth_data_dir


class MachineKeyStore:
    """封装 MachineKeyStore 相关状态与操作。"""
    def __init__(self, data_dir: Path | None = None):
        """初始化 MachineKeyStore，保存依赖并建立默认状态。"""
        self.data_dir = data_dir or cloud_auth_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "machine_x25519_key.pem"
        if not self.path.exists():
            key = X25519PrivateKey.generate()
            self.path.write_bytes(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )

    def private_key(self) -> X25519PrivateKey:
        """读取或首次生成本机 X25519 私钥。"""
        key = serialization.load_pem_private_key(self.path.read_bytes(), password=None)
        if not isinstance(key, X25519PrivateKey):
            raise ValueError("本机许可证私钥类型错误")
        return key

    def private_key_bytes(self) -> bytes:
        """导出本机私钥的原始字节。"""
        return self.path.read_bytes()

    def public_key(self) -> X25519PublicKey:
        """返回与本机私钥对应的 X25519 公钥。"""
        return self.private_key().public_key()

    def public_key_pem(self) -> str:
        """以 PEM 格式导出本机公钥。"""
        return self.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")

    @property
    def machine_id(self) -> str:
        """硬件特征和机器公钥共同参与，复制数据目录也不能伪装原电脑。"""
        material = "|".join(
            [platform.node(), platform.machine(), f"{uuid.getnode():012X}", self.public_key_pem()]
        )
        return "PC-" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:32].upper()

