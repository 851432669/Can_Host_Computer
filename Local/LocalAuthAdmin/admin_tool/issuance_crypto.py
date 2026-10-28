"""账本独立加密域：仅从受保护恢复凭据派生，不创建任何管理员私钥文件。"""
import hashlib
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from .auto_keys import load_recovery_key
from .credential_vault import read_secret, store_secret


def load_store_key():
    """独立HKDF上下文隔离SQLCipher与日志封装；原公钥、签发密钥均不改变。"""
    private = load_recovery_key()
    raw = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"CAN-ADMIN-ISSUANCE-SQLCIPHER-V1").derive(raw)


def state_target(path):
    identity = hashlib.sha256(str(path.resolve()).casefold().encode("utf-8")).hexdigest()
    return "CanHostComputer/Admin/IssuanceState/v1/" + identity


def known_database(path):
    """初始化标记独立于数据目录，整目录丢失也不能静默变成空库。"""
    value = read_secret(state_target(path))
    if value is not None and value != b"SQLCIPHER-ISSUANCE-V1":
        raise ValueError("签发数据库初始化标记异常，未创建空库")
    return value is not None


def remember_database(path):
    store_secret(state_target(path), b"SQLCIPHER-ISSUANCE-V1")
