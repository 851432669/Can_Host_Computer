"""本地账号信任边界：管理员签名是依据，SQLite 中的角色和期限仅为派生缓存。"""
import hashlib
import json
from datetime import datetime, timezone
from .crypto import AUTHORIZATION_FORMAT, REQUEST_FORMAT, verify_authorization
from ..security.authorization_time import parse_instant, validate_window
from .account_grant import FORMAT as ACCOUNT_FORMAT, validate_payload

BOUND_FIELDS = ("role", "authorization_days", "authorization_start_utc", "authorization_end_utc")


def signed_payload(document_text, username, machine_id):
    """登录/导入共用：验签并检查签名账号；旧机器字段仅保留历史信息，不再限制账号使用。"""
    try:
        document = json.loads(document_text)
        payload = document["payload"]
        if document.get("format") not in (AUTHORIZATION_FORMAT, ACCOUNT_FORMAT) or not isinstance(payload, dict):
            raise ValueError("授权格式无效")
        verify_authorization(payload, document["signature"])
        if document["format"] == ACCOUNT_FORMAT:
            return validate_payload(payload, username)
        if payload.get("authorization_scope") == "ACCOUNT":
            raise ValueError("旧版授权不能声明账号级权限")
        request = payload["request"]
        if (request.get("format") != REQUEST_FORMAT
                or str(request.get("username", "")).casefold() != username.casefold()
                or not isinstance(request.get("machine_id"), str) or not request["machine_id"]):
            raise ValueError("授权归属不一致")
        if payload.get("role") not in ("USER", "ADMIN"):
            raise ValueError("授权角色无效")
        validate_window(payload["authorization_start_utc"],
                        payload["authorization_end_utc"], check_time=False)
        if payload["request"].get("action") not in ("REGISTER", "RESET_PASSWORD", "EXTEND_LICENSE", "LOGIN"):
            raise ValueError("授权操作无效")
        return payload
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError("本地授权签名或归属校验失败，请重新导入管理员授权文件") from exc


def credential_payload(row, machine_id):
    """账号服务调用：密码摘要必须与原注册/改密的管理员签名一致。"""
    payload = signed_payload(row["authorization_json"], row["username"], machine_id)
    password = payload["request"].get("password")
    if (not isinstance(password, dict)
            or password.get("salt") != row["password_salt"]
            or password.get("hash") != row["password_hash"]
            or password.get("iterations") != row["password_iterations"]):
        raise ValueError("本地账号数据与管理员签名不一致")
    return payload


def validate_active_grant(grant, *, now=None):
    """调用方先验签；兼容旧延期的增量区间，首次注册绝不提前生效。

    历史签发器把延期 start 设为旧 end。已签名的旧期限及签发时间证明
    这是连续续期，而非未来首次授权；不依赖可编辑的数据库展示字段。
    """
    start = grant["authorization_start_utc"]
    request = grant["request"]
    action = request.get("action")
    if grant.get("authorization_scope") != "ACCOUNT" and action in ("EXTEND_LICENSE", "RESET_PASSWORD", "LOGIN"):
        previous_start = request.get("current_authorization_start_utc")
        previous_end = request.get("current_authorization_end_utc")
        first, last = validate_window(previous_start, previous_end, check_time=False)
        issued = parse_instant(grant["authorized_at_utc"])
        new_start = parse_instant(start)
        new_end = parse_instant(grant["authorization_end_utc"])
        continuous = (new_start <= last and issued < last and first < last
                      and new_end >= last)
        if continuous:
            # 签发时既有期限尚未结束；续期立即承接旧授权，保留原协议语义。
            start = min(new_start, issued).isoformat()
    return validate_window(start, grant["authorization_end_utc"], now=now)


def validated_account(row, machine_id, *, check_time=True):
    """登录与操作前复核共用；兼容旧注册签名，旧延期缺少证据时明确拒绝。"""
    base = credential_payload(row, machine_id)
    proof = row["grant_authorization_json"] if "grant_authorization_json" in row.keys() else ""
    grant = signed_payload(proof, row["username"], machine_id) if proof else base
    if base.get("account_id") != grant.get("account_id"):
        raise ValueError("账号与当前授权签名身份不一致")
    if any(row[field] != grant.get(field) for field in BOUND_FIELDS):
        raise ValueError("授权角色或期限缺少一致的签名依据，请重新导入原管理员授权文件（无需重新注册）")
    if check_time:
        validate_active_grant(grant, now=datetime.now(timezone.utc))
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
