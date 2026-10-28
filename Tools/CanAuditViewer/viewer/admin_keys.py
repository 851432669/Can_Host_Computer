"""仅供受控初始化导入原密钥；正常工具运行时使用Windows凭据保管库。"""
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from app.preferences.windows_secret import unprotect

ENTROPY = b"CAN-AUDIT-ADMIN-PRIVATE-V1"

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
