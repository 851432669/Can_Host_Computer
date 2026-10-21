"""登录会话到账号存储域的映射；目录、密钥、队列不以当前文本框内容作为身份。"""
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import secrets
import tempfile
from ..preferences.windows_secret import protect, unprotect

@dataclass(frozen=True)
class AuditScope:
    """GUI验证登录后创建，后台只传递该不可变上下文；不能写入日志或上传密钥。"""
    directory: Path
    owner_id: str
    username: str
    namespace: str
    key: bytes = field(repr=False)
    account_id: str = ""
    recovery_error: str = ""

def account_scope(session, edition, server_url=""):
    """按Local/Cloud、服务器、不可变账号ID建立独立存储，修改密码不影响日志密钥。"""
    username = str(getattr(session, "username", "LOCAL")).strip()
    identity = getattr(session, "account_id", "") or getattr(session, "user_id", "")
    if not isinstance(identity, str) or not identity:
        identity = "legacy-name:" + username.casefold()
    namespace = edition + ":" + server_url.strip().rstrip("/").casefold()
    owner = hashlib.sha256((namespace + "\0" + identity).encode()).hexdigest()
    base = Path(os.environ.get("CAN_UPGRADE_DATA_DIR") or
                str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "STM32CANUpgrade"))
    directory = base / "audit_v2" / edition / owner
    directory.mkdir(parents=True, exist_ok=True)
    envelope = directory / "key.dpapi"
    entropy = ("CAN-AUDIT-V2:" + owner).encode()
    if envelope.exists():
        key = unprotect(envelope.read_bytes(), entropy)
    else:
        key = secrets.token_bytes(32)
        blob = protect(key, entropy)
        # 临时文件+硬链接创建，避免并行启动覆盖已有密钥；失败不生成明文替代文件。
        descriptor, temporary = tempfile.mkstemp(prefix=".key-", dir=directory)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(blob)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, envelope)
            except FileExistsError:
                key = unprotect(envelope.read_bytes(), entropy)
        finally:
            Path(temporary).unlink(missing_ok=True)
    if len(key) != 32:
        raise ValueError("账号日志密钥损坏，不能覆盖原密钥")
    # 管理员恢复仅增加公钥封装，失败不能影响原有本机登录与烧录安全。
    from .audit_recovery import ensure_recovery
    recovery_error = ""
    try:
        ensure_recovery(directory, key, owner)
    except (OSError, ValueError) as exc:
        recovery_error = str(exc)
    return AuditScope(directory, owner, username, namespace, key, identity, recovery_error)
