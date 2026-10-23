"""机器私钥落盘边界：身份层调用，用户级 DPAPI 封装，绝不输出明文备份。"""
import hmac
import os
from pathlib import Path
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from ..preferences.windows_secret import protect, unprotect

MAGIC = b"CAN-MACHINE-KEY-DPAPI-V1\n"
ENTROPY = b"STM32-CAN-CLOUD-MACHINE-X25519-V1"
MAX_SIZE = 64 * 1024


def validate_private(raw):
    """存储层与身份层共用；拒绝损坏或错误类型的私钥，不以新密钥替代。"""
    try:
        key = serialization.load_pem_private_key(raw, password=None)
        if not isinstance(key, X25519PrivateKey):
            raise ValueError("type")
        return key
    except (ValueError, TypeError) as exc:
        raise ValueError("机器身份密钥损坏，请保留原文件并联系管理员，不能删除后重新生成") from exc


def decode_stored(blob):
    """读取层调用；仅明确的旧 PEM 可迁移，损坏的 DPAPI 内容不能回退成明文。"""
    if len(blob) > MAX_SIZE:
        raise ValueError("机器身份密钥文件过大，请联系管理员")
    if blob.startswith(MAGIC):
        try:
            raw = unprotect(blob[len(MAGIC):], ENTROPY)
        except (OSError, ValueError) as exc:
            raise ValueError("机器身份密钥无法解密，请使用原 Windows 账户；请勿删除或覆盖密钥文件") from exc
    elif blob.startswith(b"-----BEGIN PRIVATE KEY-----"):
        raw = blob
    else:
        raise ValueError("机器身份密钥格式无效，请保留原文件并联系管理员")
    validate_private(raw)
    return raw


def protected_blob(raw):
    """写盘前调用；加密后立刻解密核对，失败时不创建明文替代文件。"""
    validate_private(raw)
    blob = MAGIC + protect(raw, ENTROPY)
    if not hmac.compare_digest(decode_stored(blob), raw):
        raise ValueError("机器身份密钥保护校验失败，原文件保持不变")
    return blob


def persist_protected(path, raw, *, original=None):
    """初始化/迁移共用：仅写密文临时文件，fsync 后原子替换；新建禁止覆盖。"""
    blob = protected_blob(raw)
    descriptor, name = tempfile.mkstemp(prefix=".machine-key-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        # 从实际临时文件复验，不只验证内存中的封装。
        if not hmac.compare_digest(decode_stored(temporary.read_bytes()), raw):
            raise ValueError("机器身份密钥写入校验失败")
        if original is None:
            try:
                os.link(temporary, path)
            except FileExistsError:
                return decode_stored(path.read_bytes())  # 并行初始化只接受先创建的身份。
        else:
            current = path.read_bytes()
            if current != original:
                restored = decode_stored(current)
                if not hmac.compare_digest(restored, raw):
                    raise ValueError("机器身份密钥被其他进程更改，停止迁移")
                return restored
            os.replace(temporary, path)
        return raw
    finally:
        temporary.unlink(missing_ok=True)


def load_or_create(path):
    """身份层初始化入口；保留旧文件名与原公钥，仅替换文件内容的保护格式。"""
    if path.is_symlink():
        raise ValueError("机器身份密钥不能是符号链接")
    if path.exists():
        blob = path.read_bytes()
        raw = decode_stored(blob)
        if not blob.startswith(MAGIC):
            return persist_protected(path, raw, original=blob)
        return raw
    key = X25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    return persist_protected(path, raw)
