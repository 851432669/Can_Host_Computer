"""机器绑定离线许可证的签名、混合加密和本地验证协议。"""

from __future__ import annotations

import base64
import json
import os
import struct
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.services.signing_payload import canonical_payload


MAGIC = b"CANLIC01"
AAD = b"STM32-CAN-CLOUD-LICENSE-V1"


class LicenseValidationError(ValueError):
    """许可证无法解密、签名无效、机器不匹配或已经过期。"""


def _derive_key(shared_secret: bytes, salt: bytes) -> bytes:
    """执行derive key内部辅助逻辑。"""
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=salt, info=AAD
    ).derive(shared_secret)


def issue_encrypted_license(
    payload: dict,
    machine_public_key: X25519PublicKey,
    signing_private_key: Ed25519PrivateKey,
) -> bytes:
    """先签名许可证正文，再使用仅目标电脑可解密的临时共享密钥加密。"""
    payload_bytes = canonical_payload(payload)
    envelope = canonical_payload(
        {
            "payload": payload,
            "signature": base64.b64encode(
                signing_private_key.sign(payload_bytes)
            ).decode("ascii"),
        }
    )
    ephemeral_private = X25519PrivateKey.generate()
    ephemeral_public = ephemeral_private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(ephemeral_private.exchange(machine_public_key), salt)
    ciphertext = AESGCM(key).encrypt(nonce, envelope, AAD)
    return MAGIC + ephemeral_public + salt + nonce + struct.pack(">I", len(ciphertext)) + ciphertext


def decrypt_license(
    blob: bytes,
    machine_private_key: X25519PrivateKey,
    signing_public_key: Ed25519PublicKey,
    *,
    expected_machine_id: str,
    now: datetime | None = None,
) -> dict:
    """解密、验签并执行机器与有效期校验，任一步失败都不返回部分数据。"""
    try:
        minimum = len(MAGIC) + 32 + 16 + 12 + 4 + 16
        if len(blob) < minimum or blob[: len(MAGIC)] != MAGIC:
            raise LicenseValidationError("许可证格式无效")
        offset = len(MAGIC)
        ephemeral_raw = blob[offset : offset + 32]
        offset += 32
        salt = blob[offset : offset + 16]
        offset += 16
        nonce = blob[offset : offset + 12]
        offset += 12
        ciphertext_size = struct.unpack(">I", blob[offset : offset + 4])[0]
        offset += 4
        ciphertext = blob[offset:]
        if ciphertext_size != len(ciphertext):
            raise LicenseValidationError("许可证长度无效")
        ephemeral_public = X25519PublicKey.from_public_bytes(ephemeral_raw)
        key = _derive_key(machine_private_key.exchange(ephemeral_public), salt)
        envelope = json.loads(AESGCM(key).decrypt(nonce, ciphertext, AAD))
        payload = envelope["payload"]
        signature = base64.b64decode(envelope["signature"], validate=True)
        signing_public_key.verify(signature, canonical_payload(payload))
    except LicenseValidationError:
        raise
    except (InvalidTag, InvalidSignature, ValueError, KeyError, json.JSONDecodeError) as exc:
        raise LicenseValidationError("许可证解密或签名验证失败") from exc

    if payload.get("machine_id") != expected_machine_id:
        raise LicenseValidationError("许可证不属于当前电脑")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    not_before = datetime.fromisoformat(str(payload["not_before"]).replace("Z", "+00:00"))
    expires_at = datetime.fromisoformat(str(payload["expires_at"]).replace("Z", "+00:00"))
    if current < not_before:
        raise LicenseValidationError("许可证尚未生效")
    if current > expires_at:
        raise LicenseValidationError("许可证已经过期")
    return payload
