"""本地账号信任边界：管理员签名是依据，SQLite 中的角色和期限仅为派生缓存。"""
import hashlib
import json
from datetime import datetime, timezone
from .crypto import AUTHORIZATION_FORMAT, REQUEST_FORMAT, verify_authorization

BOUND_FIELDS = ("role", "authorization_days", "authorization_start_utc", "authorization_end_utc")


def signed_payload(document_text, username, machine_id):
    """登录/导入共用：验签并检查签名申请的账号与机器，不信任外部文件名。"""
    try:
        document = json.loads(document_text)
        payload = document["payload"]
        if document.get("format") != AUTHORIZATION_FORMAT or not isinstance(payload, dict):
            raise ValueError("授权格式无效")
        verify_authorization(payload, document["signature"])
        request = payload["request"]
        if (request.get("format") != REQUEST_FORMAT
                or str(request.get("username", "")).casefold() != username.casefold()
                or request.get("machine_id") != machine_id):
            raise ValueError("授权归属不一致")
        if payload.get("role") not in ("USER", "ADMIN"):
            raise ValueError("授权角色无效")
        for field in ("authorization_start_utc", "authorization_end_utc"):
            if datetime.fromisoformat(payload[field].replace("Z", "+00:00")).tzinfo is None:
                raise ValueError("授权时间缺少时区")
        start = datetime.fromisoformat(payload["authorization_start_utc"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(payload["authorization_end_utc"].replace("Z", "+00:00"))
        if end <= start:
            raise ValueError("授权期限无效")
        if payload["request"].get("action") not in ("REGISTER", "RESET_PASSWORD", "EXTEND_LICENSE", "LOGIN"):
            raise ValueError("授权操作无效")
        return payload
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError("本地授权签名或归属校验失败，请重新导入管理员授权文件") from exc


def credential_payload(row, machine_id):
    """账号服务调用：密码摘要必须与原注册/改密的管理员签名一致。"""
    payload = signed_payload(row["authorization_json"], row["username"], machine_id)
    password = payload["request"].get("password")
    if (row["machine_id"] != machine_id or not isinstance(password, dict)
            or password.get("salt") != row["password_salt"]
            or password.get("hash") != row["password_hash"]
            or password.get("iterations") != row["password_iterations"]):
        raise ValueError("本地账号数据与管理员签名不一致")
    return payload


def validated_account(row, machine_id, *, check_time=True):
    """登录与操作前复核共用；兼容旧注册签名，旧延期缺少证据时明确拒绝。"""
    base = credential_payload(row, machine_id)
    proof = row["grant_authorization_json"] if "grant_authorization_json" in row.keys() else ""
    grant = signed_payload(proof, row["username"], machine_id) if proof else base
    if any(row[field] != grant.get(field) for field in BOUND_FIELDS):
        raise ValueError("授权角色或期限缺少一致的签名依据，请重新导入原管理员授权文件（无需重新注册）")
    if check_time:
        end = datetime.fromisoformat(grant["authorization_end_utc"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > end:
            raise ValueError("账号授权已经过期，请申请续期授权")
    return grant


def credential_stamp(row):
    """会话只记签名凭据指纹；密码重置后旧内存会话不能继续执行设备操作。"""
    return hashlib.sha256(row["authorization_json"].encode("utf-8")).hexdigest()


def restore_legacy_grant(store, document_text, payload, machine_id):
    """导入层专用：原延期文件已消费但未保存签名时，仅恢复证据，不改角色或期限。"""
    request = payload["request"]
    if request.get("action") != "EXTEND_LICENSE":
        return False
    row = store.user(str(request["username"]))
    if row is None or row["grant_authorization_json"]:
        return False
    credential_payload(row, machine_id)
    grant = signed_payload(document_text, row["username"], machine_id)
    if any(row[field] != grant.get(field) for field in BOUND_FIELDS):
        raise ValueError("原延期文件与本机授权期限不一致，不能恢复，请管理员核对签发历史")
    with store.connection:
        store.connection.execute("UPDATE local_users SET grant_authorization_json=? WHERE username=?",
                                 (document_text, row["username"]))
    return True
