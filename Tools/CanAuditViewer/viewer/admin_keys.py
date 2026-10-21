"""管理员密钥文件管理：无账号签发/许可证；私钥不进入普通客户端或查看器EXE。"""
from pathlib import Path
import sys
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from app.preferences.windows_secret import protect, unprotect

ENTROPY = b"CAN-AUDIT-ADMIN-PRIVATE-V1"

def default_key_file():
    """管理员本机默认私钥受DPAPI保护；发行目录与普通客户端目录严格分离。"""
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    return root / "admin-only/audit_admin_private.dpapi"

def load_private_key(path, password=None):
    """本机DPAPI文件或密码保护的跨机备份；只在内存返回私钥，不打印/记录密码。"""
    path = Path(path)
    if path.stat().st_size > 16384:
        raise ValueError("管理员私钥文件过大")
    raw = path.read_bytes()
    if path.suffix.lower() == ".dpapi":
        key = X25519PrivateKey.from_private_bytes(unprotect(raw, ENTROPY))
    else:
        key = serialization.load_pem_private_key(raw, password=password)
    if not isinstance(key, X25519PrivateKey):
        raise ValueError("需要审计恢复X25519私钥，不能使用账号签发私钥")
    return key

def provision(path):
    """首次部署创建独立恢复私钥；已有文件只加载不覆盖，避免历史日志失去恢复能力。"""
    path = Path(path)
    if path.exists():
        key = load_private_key(path)
    else:
        key = X25519PrivateKey.generate()
        raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                serialization.NoEncryption())
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(protect(raw, ENTROPY))
    return key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo).decode()

def save_backup(key, target, password):
    """管理员显式导出密码加密PKCS8备份，可转交可信工程师，目标存在则拒绝覆盖。"""
    if not password:
        raise ValueError("管理员私钥备份密码不能为空")
    encrypted = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.BestAvailableEncryption(password))
    with Path(target).open("xb") as stream:
        stream.write(encrypted)
    return Path(target)
