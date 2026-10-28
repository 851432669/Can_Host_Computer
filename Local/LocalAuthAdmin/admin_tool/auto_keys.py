"""管理员私钥自动加载：按用途和内置公钥指纹从当前Windows保管库取用。"""
import hashlib
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from app.auth.crypto import load_public_key
from app.storage.audit_recovery import configured_public_key
from .credential_vault import read_secret, store_secret


def public_bytes(key):
    """配对校验仅使用公钥，界面和日志不显示私钥材料。"""
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def expected_public(purpose):
    """两个密钥用途独立，不能用账号签发私钥替代日志恢复私钥。"""
    if purpose == "signing":
        return load_public_key()
    if purpose == "recovery":
        return configured_public_key()
    raise ValueError("未知管理员密钥用途")


def target_name(purpose, public):
    """公钥轮换会使用新的保管库条目，绝不静默覆盖旧信任体系。"""
    identity = hashlib.sha256(public_bytes(public)).hexdigest()
    return f"CanHostComputer/Admin/{purpose}/v1/{identity}"


def load_key(purpose):
    """运行时仅从OS凭据加载到内存，不查找、创建或导出私钥文件。"""
    public = expected_public(purpose)
    raw = read_secret(target_name(purpose, public))
    if raw is None:
        raise ValueError("当前Windows用户尚未配置管理员凭据，请由管理员完成一次受控初始化")
    if len(raw) != 32:
        raise ValueError("管理员凭据长度无效")
    key_type = Ed25519PrivateKey if purpose == "signing" else X25519PrivateKey
    key = key_type.from_private_bytes(raw)
    if public_bytes(key.public_key()) != public_bytes(public):
        raise ValueError("管理员凭据与内置公钥不匹配，未执行操作")
    return key


def load_signing_key():
    """签发页在用户确认签发后调用，默认不要求选择文件或输入路径。"""
    return load_key("signing")


def load_recovery_key():
    """日志页正常启动时自动加载；发行自检明确跳过此入口。"""
    return load_key("recovery")


def install_existing_key(purpose, key):
    """只供受控初始化；校验已有密钥配对后保存到OS，不生成新密钥。"""
    key_type = Ed25519PrivateKey if purpose == "signing" else X25519PrivateKey
    public = expected_public(purpose)
    if not isinstance(key, key_type) or public_bytes(key.public_key()) != public_bytes(public):
        raise ValueError("原管理员私钥与当前内置公钥不匹配，未写入保管库")
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    return store_secret(target_name(purpose, public), raw)
