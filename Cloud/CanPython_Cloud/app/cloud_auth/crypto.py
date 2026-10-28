"""与 CloudServer 一致的 CANLIC01 许可证协议实现。"""

from __future__ import annotations

import base64
import json
import os
import struct
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from ..security.authorization_time import validate_window
from .account_license import MAGIC as ACCOUNT_MAGIC, decode_account_license


MAGIC = b"CANLIC01"
AAD = b"STM32-CAN-CLOUD-LICENSE-V1"
# 完整blob固定头：magic(8)+临时公钥(32)+盐(16)+nonce(12)+长度(4)。
MIN_LICENSE_BLOB_BYTES = 8 + 32 + 16 + 12 + 4
# AESGCM认证标签最小密文空间；更短的密文必然无法通过验签。
MIN_CIPHERTEXT_BYTES = 16
# 输入保护上限：含头与密文的完整blob不得超过1 MiB，单位是字节不是字符数。
MAX_LICENSE_BLOB_BYTES = 1024 * 1024


def canonical_json(value: object) -> bytes:
    """按稳定字段顺序生成用于签名校验的 JSON 字节。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _key(secret: bytes, salt: bytes) -> bytes:
    """执行key内部辅助逻辑。"""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=AAD).derive(secret)


def issue_encrypted_license(payload: dict, machine_public_key: X25519PublicKey,
                            signing_private_key: Ed25519PrivateKey) -> bytes:
    """仅供协议测试使用；正式上位机不持有服务器签名私钥。"""
    envelope = canonical_json({
        "payload": payload,
        "signature": base64.b64encode(signing_private_key.sign(canonical_json(payload))).decode("ascii"),
    })
    ephemeral = X25519PrivateKey.generate()
    public_raw = ephemeral.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    salt, nonce = os.urandom(16), os.urandom(12)
    ciphertext = AESGCM(_key(ephemeral.exchange(machine_public_key), salt)).encrypt(nonce, envelope, AAD)
    return MAGIC + public_raw + salt + nonce + struct.pack(">I", len(ciphertext)) + ciphertext


def decrypt_license(blob: bytes, private_key: X25519PrivateKey,
                    signing_public_key: Ed25519PublicKey, machine_id: str) -> dict:
    """解密并验证服务器签发的离线许可证。"""
    # 大小上限在密钥交换/解密/JSON解析等昂贵步骤之前拒绝，单位为字节。
    if len(blob) > MAX_LICENSE_BLOB_BYTES:
        raise ValueError("许可证数据超过 1 MiB 大小上限")
    if blob.startswith(ACCOUNT_MAGIC):
        payload, _state = decode_account_license(blob, signing_public_key)
        validate_window(payload["not_before"], payload["expires_at"],
                        future_message="许可证尚未生效", expired_message="账号授权到期")
        return payload
    try:
        if len(blob) < MIN_LICENSE_BLOB_BYTES:
            raise ValueError("header")
        if blob[:8] != MAGIC:
            raise ValueError("magic")
        offset = 8
        ephemeral = X25519PublicKey.from_public_bytes(blob[offset:offset + 32]); offset += 32
        salt = blob[offset:offset + 16]; offset += 16
        nonce = blob[offset:offset + 12]; offset += 12
        size = struct.unpack(">I", blob[offset:offset + 4])[0]; offset += 4
        ciphertext = blob[offset:]
        # 声明长度仅与实际密文长度比较，不按不可信声明分配内存；
        # 密文短于GCM标签长度时必然无法解密，提前拒绝。
        if size != len(ciphertext) or len(ciphertext) < MIN_CIPHERTEXT_BYTES:
            raise ValueError("size")
        envelope = json.loads(AESGCM(_key(private_key.exchange(ephemeral), salt)).decrypt(nonce, ciphertext, AAD))
        # 结构边界：解密与验签成功不代表内容可用。信封或载荷不是JSON对象、
        # 签名不是字符串时，后续取字段会抛出未归一化的TypeError/AttributeError，
        # 因此在此统一按结构错误拒绝；struct.error覆盖被截断的文件头。
        if (not isinstance(envelope, dict)
                or not isinstance(envelope.get("payload"), dict)
                or not isinstance(envelope.get("signature"), str)):
            raise ValueError("structure")
        payload = envelope["payload"]
        signing_public_key.verify(base64.b64decode(envelope["signature"], validate=True), canonical_json(payload))
    except (TypeError, ValueError, KeyError, InvalidTag, InvalidSignature, json.JSONDecodeError, struct.error) as exc:
        raise ValueError("许可证解密或签名验证失败") from exc
    # 关键结构字段缺失时给出可理解提示；字段值与日期时区校验由后续任务处理。
    for field in ("machine_id", "not_before", "expires_at"):
        if field not in payload:
            raise ValueError("许可证数据不完整，请联系管理员重新下载许可证")
    if payload.get("machine_id") != machine_id:
        raise ValueError("许可证不属于当前电脑")
    validate_window(payload["not_before"], payload["expires_at"],
                    now=datetime.now(timezone.utc), future_message="许可证尚未生效",
                    expired_message="账号授权到期")
    return payload
