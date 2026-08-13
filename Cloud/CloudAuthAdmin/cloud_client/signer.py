"""Ed25519 私钥操作；网络层和 GUI 均不能直接读取私钥细节。"""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class LocalEd25519Signer:
    def __init__(self, private_key_path: Path):
        private_key = serialization.load_pem_private_key(
            private_key_path.read_bytes(), password=None
        )
        if not isinstance(private_key, Ed25519PrivateKey):
            raise ValueError("签发私钥不是 Ed25519 类型")
        self._private_key = private_key

    @property
    def key_id(self) -> str:
        raw = self._private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        return hashlib.sha256(raw).hexdigest()[:16]

    @property
    def public_key_pem(self) -> str:
        value = self._private_key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        return value.decode("ascii")

    def sign_base64(self, payload_base64: str, expected_sha256: str) -> str:
        """签名前再次校验服务器声明的摘要，避免传输内容被替换。"""
        raw_payload = base64.b64decode(payload_base64, validate=True)
        actual_sha256 = hashlib.sha256(raw_payload).hexdigest()
        if actual_sha256 != expected_sha256:
            raise ValueError("待签载荷 SHA256 不一致，已拒绝签名")
        signature = self._private_key.sign(raw_payload)
        return base64.b64encode(signature).decode("ascii")

