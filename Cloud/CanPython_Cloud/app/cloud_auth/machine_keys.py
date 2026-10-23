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
from .machine_key_storage import load_or_create, decode_stored, validate_private


class MachineKeyStore:
    """封装 MachineKeyStore 相关状态与操作。"""
    def __init__(self, data_dir: Path | None = None):
        """初始化 MachineKeyStore，保存依赖并建立默认状态。"""
        self.data_dir = data_dir or cloud_auth_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "machine_x25519_key.pem"
        # 沿用旧路径，原地替换为 DPAPI 密文；旧版程序将明确失败，不会误建新身份。
        load_or_create(self.path)

    def private_key(self) -> X25519PrivateKey:
        """读取或首次生成本机 X25519 私钥。"""
        return validate_private(self.private_key_bytes())

    def private_key_bytes(self) -> bytes:
        """仅向内存中的许可证算法提供原 PEM；落盘内容始终为用户级 DPAPI 密文。"""
        return decode_stored(self.path.read_bytes())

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

