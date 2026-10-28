"""新版账号级签名授权；可在多台电脑安装，电脑标识只进入执行审计。"""
import base64
import json
import uuid
from . import crypto
from ..security.authorization_time import validate_window, parse_instant

FORMAT = "STM32_CAN_ACCOUNT_AUTHORIZATION_V2"


def validate_password_record(value):
    """签发及导入边界共用：拒绝缺失凭据和异常昂贵的密码派生参数。"""
    try:
        if (not isinstance(value, dict) or value.get("algorithm") != "PBKDF2-HMAC-SHA256"
                or type(value.get("iterations")) is not int
                or not 10000 <= value["iterations"] <= 1000000
                or len(base64.b64decode(value["salt"], validate=True)) != 16
                or len(base64.b64decode(value["hash"], validate=True)) != 32):
            raise ValueError("credentials")
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("申请缺少有效的密码派生信息") from exc
    return value


def validate_payload(payload, username):
    """调用方必须先验签；只对明确的 V2 账号授权取消机器归属限制。"""
    request = payload["request"]
    if not isinstance(request, dict) or not username.strip():
        raise ValueError("账号授权缺少申请信息")
    if (payload.get("authorization_scope") != "ACCOUNT"
            or request.get("format") != crypto.REQUEST_FORMAT
            or str(request.get("username", "")).casefold() != username.casefold()
            or request.get("action") not in ("REGISTER", "EXTEND_LICENSE", "RESET_PASSWORD", "LOGIN")
            or payload.get("role") not in ("USER", "ADMIN")
            or type(payload.get("revision")) is not int or payload["revision"] < 1
            or type(payload.get("authorization_days")) is not int or not 1 <= payload["authorization_days"] <= 3650):
        raise ValueError("账号授权格式或归属无效")
    for field in ("authorized_at_utc", "account_created_at_utc", "registered_at_bjt",
                  "authorized_at_bjt", "authorization_start_bjt", "authorization_end_bjt"):
        parse_instant(payload[field])
    uuid.UUID(payload["account_id"])
    uuid.UUID(payload["authorization_id"])
    validate_password_record(request.get("password"))
    validate_window(payload["authorization_start_utc"], payload["authorization_end_utc"], check_time=False)
    return payload


def install_account_grant(service, document):
    """导入完整账号快照，不依赖另一台电脑的 pending 记录；安装后仍须密码登录。"""
    from .signed_account import signed_payload, validated_account
    payload = document.get("payload")
    request = payload.get("request") if isinstance(payload, dict) else None
    username = str(request.get("username", "")) if isinstance(request, dict) else ""
    text = json.dumps(document, ensure_ascii=False)
    payload = signed_payload(text, username, service.machine_id)
    validate_window(payload["authorization_start_utc"], payload["authorization_end_utc"])
    old = service.store.user(username)
    if old:
        previous = validated_account(old, service.machine_id, check_time=False)
        if previous.get("authorization_scope") == "ACCOUNT":
            if payload["account_id"] != previous["account_id"]:
                raise ValueError("同名账号属于另一份授权，不能覆盖现有账号")
            if payload["revision"] <= previous["revision"]:
                raise ValueError("该授权已经安装或版本过旧，请使用最新授权")
    if service.store.authorization_used(payload["authorization_id"]):
        raise ValueError("该授权文件已经使用过")
    write_account_snapshot(service, document, created_at=payload["account_created_at_utc"], machine_id="")
    return "IMPORT_ACCOUNT", None


def write_account_snapshot(service, document, *, created_at, machine_id):
    """仅由已完整验签的V1/V2导入层调用；凭据和消费记录在同一事务写入。"""
    payload = document["payload"]
    text = json.dumps(document, ensure_ascii=False)
    username = payload["request"]["username"]
    request, password = payload["request"], payload["request"]["password"]
    values = (username, request.get("display_name", ""), machine_id, payload["role"],
              password["salt"], password["hash"], password["iterations"], text,
              payload["authorized_at_utc"], payload["registered_at_bjt"],
              payload["authorized_at_utc"], payload["authorized_at_bjt"], payload["authorization_days"],
              payload["authorization_start_utc"], payload["authorization_end_utc"],
              payload["authorization_start_bjt"], payload["authorization_end_bjt"],
              created_at, payload["authorized_at_utc"], text)
    with service.store.connection as db:
        db.execute("""INSERT INTO local_users(username,display_name,machine_id,role,
            password_salt,password_hash,password_iterations,authorization_json,
            registered_at_utc,registered_at_bjt,authorized_at_utc,authorized_at_bjt,
            authorization_days,authorization_start_utc,authorization_end_utc,
            authorization_start_bjt,authorization_end_bjt,created_at_utc,updated_at_utc,grant_authorization_json)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name,machine_id=excluded.machine_id,
            role=excluded.role,password_salt=excluded.password_salt,password_hash=excluded.password_hash,
            password_iterations=excluded.password_iterations,authorization_json=excluded.authorization_json,
            authorized_at_utc=excluded.authorized_at_utc,authorized_at_bjt=excluded.authorized_at_bjt,
            authorization_days=excluded.authorization_days,authorization_start_utc=excluded.authorization_start_utc,
            authorization_end_utc=excluded.authorization_end_utc,authorization_start_bjt=excluded.authorization_start_bjt,
            authorization_end_bjt=excluded.authorization_end_bjt,updated_at_utc=excluded.updated_at_utc,
            grant_authorization_json=excluded.grant_authorization_json""", values)
        db.execute("INSERT INTO consumed_authorizations VALUES(?,?,?,?)",
                   (payload["authorization_id"], request["request_id"], request["action"], payload["authorized_at_utc"]))
        db.execute("DELETE FROM pending_auth_requests WHERE request_id=?", (request["request_id"],))
