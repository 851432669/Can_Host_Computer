"""管理员跨机恢复封装：客户端仅持公钥，独立查看器持私钥；不改变原数据库密钥。"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

FORMAT = "CAN-AUDIT-ADMIN-RECOVERY-1"

def public_key_id(public_key):
    """公钥指纹只用于配对和诊断，不是私钥或解密密码。"""
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()

def configured_public_key():
    """只读取发行包内公钥，禁止从用户日志目录自动替换受信公钥。"""
    key = serialization.load_pem_public_key(Path(__file__).with_name("audit_admin_public.pem").read_bytes())
    if not isinstance(key, X25519PublicKey):
        raise ValueError("管理员恢复公钥格式错误")
    return key

def _context(owner, key_id):
    """绑定账号目录和管理员公钥指纹，其他账号/其他私钥不能混用封装。"""
    if not re.fullmatch(r"[0-9a-f]{64}", owner):
        raise ValueError("账号存储域标识无效，请保留原账号目录名")
    return (FORMAT + ":" + owner + ":" + key_id).encode()

def _derive(shared, context):
    """使用标准HKDF分域派生一次性封装密钥，不复用固件AES/HMAC或账号密码。"""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=context).derive(shared)

def wrap_key(key, owner, public_key):
    """客户端生成临时X25519密钥，仅将账号随机数据密钥认证加密后写入封装。"""
    if len(key) != 32:
        raise ValueError("日志密钥长度错误")
    recipient = public_key_id(public_key)
    context = _context(owner, recipient)
    ephemeral = X25519PrivateKey.generate()
    nonce = secrets.token_bytes(12)
    encode = lambda value: base64.b64encode(value).decode("ascii")
    return {"format": FORMAT, "owner_id": owner, "key_id": recipient,
            "ephemeral_public": encode(ephemeral.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw)),
            "nonce": encode(nonce),
            "ciphertext": encode(AESGCM(_derive(ephemeral.exchange(public_key), context)).encrypt(nonce, key, context)),
            "key_check": hashlib.sha256(context + key).hexdigest()}

def unwrap_key(envelope, owner, private_key):
    """独立管理员查看器调用；校验归属、指纹和GCM标签后，密钥仅在内存返回。"""
    if not isinstance(private_key, X25519PrivateKey):
        raise ValueError("需要X25519管理员私钥")
    recipient = public_key_id(private_key.public_key())
    if (envelope.get("format") != FORMAT or envelope.get("owner_id") != owner or
            envelope.get("key_id") != recipient):
        raise ValueError("管理员密钥不匹配或日志账号目录名已改变")
    context = _context(owner, recipient)
    try:
        decode = lambda name: base64.b64decode(envelope[name], validate=True)
        ephemeral, nonce, cipher = decode("ephemeral_public"), decode("nonce"), decode("ciphertext")
        if len(ephemeral) != 32 or len(nonce) != 12 or len(cipher) != 48:
            raise ValueError("封装长度无效")
        shared = private_key.exchange(X25519PublicKey.from_public_bytes(ephemeral))
        key = AESGCM(_derive(shared, context)).decrypt(nonce, cipher, context)
        if hashlib.sha256(context + key).hexdigest() != envelope.get("key_check"):
            raise ValueError("密钥摘要不匹配")
        return key
    except Exception as exc:
        raise ValueError("管理员恢复文件损坏或被修改，无法解密") from exc

def read_envelope(path):
    """封装体积严格限于4KiB，避免把任意大文件当成恢复配置加载。"""
    with Path(path).open("rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("管理员恢复文件过大")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("管理员恢复文件格式错误")
    return value

def ensure_recovery(directory, key, owner, public_key=None):
    """原电脑登录后补建恢复文件；已有同一有效封装不重写，不修改数据库或DPAPI。"""
    public_key = public_key or configured_public_key()
    path = Path(directory) / "key.admin.json"
    recipient = public_key_id(public_key)
    context = _context(owner, recipient)
    if path.exists():
        old = read_envelope(path)
        if old.get("key_id") != recipient:
            raise ValueError("恢复公钥已变更，需管理员处理；原恢复文件保留")
        if (old.get("format") == FORMAT and old.get("owner_id") == owner and
                old.get("key_check") == hashlib.sha256(context + key).hexdigest()):
            return path
        raise ValueError("已有恢复文件异常，已保留原文件")
    blob = json.dumps(wrap_key(key, owner, public_key), ensure_ascii=False).encode()
    descriptor, temporary = tempfile.mkstemp(prefix=".recovery-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        # 排他创建，不覆盖并发登录已经生成的封装；源密钥始终不变。
        try:
            os.link(temporary, path)
        except FileExistsError:
            pass
    finally:
        Path(temporary).unlink(missing_ok=True)
    return path
