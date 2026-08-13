"""离线授权文件的规范化、机器绑定和Ed25519签名校验。"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import sys
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


REQUEST_FORMAT = "STM32_CAN_AUTH_REQUEST_V1"
AUTHORIZATION_FORMAT = "STM32_CAN_AUTHORIZATION_V1"


def canonical_json(value: object) -> bytes:
    """使用稳定JSON编码，确保管理员端和客户端签名输入完全一致。"""
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def payload_digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def machine_public_id() -> str:
    """生成不暴露MachineGuid原文的本机绑定标识。"""
    parts = [platform.system(), platform.machine(), platform.node(), f"{uuid.getnode():012X}"]
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0,
                winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0),
            ) as key:
                parts.append(str(winreg.QueryValueEx(key, "MachineGuid")[0]))
        except OSError:
            parts.append(os.environ.get("COMPUTERNAME", "unknown"))
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest().upper()
    return "PC-" + digest[:32]


def public_key_path() -> Path:
    """兼容源码目录和PyInstaller单文件解包目录。"""
    bundled = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    candidate = bundled / "app" / "auth" / "admin_public_key.pem"
    return candidate if candidate.is_file() else Path(__file__).with_name("admin_public_key.pem")


def load_public_key() -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(public_key_path().read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("本地授权公钥类型错误")
    return key


def verify_authorization(payload: dict[str, object], signature_text: str) -> None:
    try:
        signature = base64.b64decode(signature_text, validate=True)
        load_public_key().verify(signature, canonical_json(payload))
    except (ValueError, InvalidSignature) as exc:
        raise ValueError("授权文件签名无效或内容已被修改") from exc
