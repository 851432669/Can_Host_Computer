"""可选离线发布签名：不复用授权私钥，不生成实际生产密钥，不写入客户端 EXE。"""
import base64
import json
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from .input_limits import read_limited

MAX_SIGNATURE_BYTES = 4096


def reject_authorization_key(key, root):
    """管理员签署前调用；禁止复用客户端已信任的账号/许可证签发密钥。"""
    candidate = key.public_key().public_bytes(serialization.Encoding.DER,
                                              serialization.PublicFormat.SubjectPublicKeyInfo)
    for relative in ("Local/CanPython_Local/app/auth/admin_public_key.pem",
                     "Cloud/CanPython_Cloud/app/cloud_auth/license_public_key.pem"):
        path = Path(root) / relative
        if path.is_file():
            public = serialization.load_pem_public_key(path.read_bytes())
            current = public.public_bytes(serialization.Encoding.DER,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
            if candidate == current:
                raise ValueError("发布签名不能复用账号授权或许可证签发密钥")


def verify_signature(raw, signature_path, public_key_path):
    """完整性层调用；只信任显式指定的公钥，签名文件不允许自行声明可信公钥。"""
    try:
        key = serialization.load_pem_public_key(public_key_path.read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("发布公钥必须是 Ed25519")
        envelope = json.loads(read_limited(signature_path, MAX_SIGNATURE_BYTES, "签名文件过大"))
        if (not isinstance(envelope, dict)
                or envelope.get("format") != "CAN_DESKTOP_RELEASE_SIGNATURE_V1"):
            raise ValueError("发布签名格式无效")
        key.verify(base64.b64decode(envelope["signature"], validate=True), raw)
    except (ValueError, KeyError, TypeError, InvalidSignature) as exc:
        raise ValueError("发布清单签名校验失败，请核对可信发布公钥") from exc


def sign_manifest(path, key_path, *, password, destination=None, root=None):
    """仅管理员显式调用；密码加密的独立发布密钥签署原始清单，不覆盖已有签名。"""
    from .integrity import manifest_bytes, validate_manifest, verify_manifest
    from .config import ROOT
    raw = manifest_bytes(path)
    validate_manifest(raw)
    verify_manifest(path, root=ROOT if root is None else root)
    if not password:
        raise ValueError("发布私钥必须密码加密，不能使用空密码")
    key = serialization.load_pem_private_key(Path(key_path).read_bytes(), password=password)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("发布私钥必须是 Ed25519")
    reject_authorization_key(key, ROOT if root is None else root)
    destination = Path(destination or (str(path) + ".sig"))
    document = {"format": "CAN_DESKTOP_RELEASE_SIGNATURE_V1",
                "signature": base64.b64encode(key.sign(raw)).decode("ascii")}
    encoded = (json.dumps(document, separators=(",", ":")) + "\n").encode()
    with destination.open("xb") as stream:
        stream.write(encoded)
    return destination
