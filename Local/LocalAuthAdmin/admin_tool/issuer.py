"""申请校验和账号级签发，不读取真实密钥/数据库，由GUI显式提供依赖。"""
import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
from app.auth.crypto import REQUEST_FORMAT, AUTHORIZATION_FORMAT, canonical_json
from app.auth.account_grant import FORMAT, validate_password_record
from app.security.authorization_time import validate_window, parse_instant


def stamp(value):
    """协议时间统一 UTC 秒精度。"""
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def bjt(value):
    """显示与历史记录统一北京时间。"""
    return value.astimezone(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def validate_request(request):
    """加载及最终签发均调用；坏申请在写授权和占用账号之前拒绝。"""
    if not isinstance(request, dict) or request.get("format") != REQUEST_FORMAT:
        raise ValueError("申请文件版本不正确")
    for field in ("request_id", "username", "created_at_utc", "nonce"):
        if not isinstance(request.get(field), str) or not request[field].strip():
            raise ValueError("申请文件字段不完整")
    if len(request["request_id"]) > 80 or len(request["nonce"]) > 128:
        raise ValueError("申请编号或随机标识过长")
    if len(request["username"]) > 64 or request["username"] != request["username"].strip():
        raise ValueError("申请账号格式不正确")
    if not isinstance(request.get("display_name", ""), str) or len(request.get("display_name", "")) > 120:
        raise ValueError("姓名必须为不超过120字的文本")
    if request.get("action") not in ("REGISTER", "EXTEND_LICENSE", "RESET_PASSWORD", "LOGIN"):
        raise ValueError("申请操作不受支持")
    parse_instant(request["created_at_utc"])
    if request.get("authorization_scope") not in (None, "ACCOUNT"):
        raise ValueError("申请授权范围无效")
    if request.get("authorization_scope") != "ACCOUNT" and not request.get("machine_id"):
        raise ValueError("旧版申请缺少电脑ID，请用新版客户端重新生成申请")
    if request["action"] in ("REGISTER", "RESET_PASSWORD"):
        validate_password_record(request.get("password"))
    return request


def verified_proof(text, key, username):
    """只继承管理员签名证明的角色/期限，拒绝直接信任申请里的 current_role。"""
    try:
        document = json.loads(text)
        payload = document["payload"]
        if document["format"] not in (FORMAT, AUTHORIZATION_FORMAT):
            raise ValueError("format")
        key.public_key().verify(base64.b64decode(document["signature"], validate=True), canonical_json(payload))
        if payload["request"]["username"].casefold() != username.casefold():
            raise ValueError("account")
        validate_window(payload["authorization_start_utc"], payload["authorization_end_utc"], check_time=False)
        return payload
    except Exception as exc:
        raise ValueError("当前授权证明无效，请使用原签发密钥和最新授权重新申请") from exc


def build_document(request, key, role, days, latest=None):
    """GUI传入受保护私钥；更新只继承已签名依据，旧V1仍保持原格式兼容。"""
    validate_request(request)
    now = datetime.now(timezone.utc)
    action = request["action"]
    portable = request.get("authorization_scope") == "ACCOUNT"
    account_id, revision, created = str(uuid.uuid4()), 1, stamp(now)
    signed_request = dict(request)
    if action == "REGISTER":
        start, end, registered = now, now + timedelta(days=days), bjt(now)
    elif portable:
        previous = verified_proof(request.get("current_authorization_json", ""), key, request["username"])
        credentials = verified_proof(request.get("credential_authorization_json", ""), key, request["username"])
        if latest and latest["payload"]["authorization_id"] != previous["authorization_id"]:
            raise ValueError("申请使用了旧授权，请导入最新授权后重新生成申请")
        if (previous.get("account_id") and credentials.get("account_id") != previous["account_id"]):
            raise ValueError("账号与密码证明不一致")
        account_id = previous.get("account_id") or account_id
        revision = previous.get("revision", 0) + 1
        created = previous.get("account_created_at_utc") or request["account_created_at_utc"]
        role, registered = previous["role"], previous["registered_at_bjt"]
        start, end = validate_window(previous["authorization_start_utc"], previous["authorization_end_utc"], check_time=False)
        if action == "EXTEND_LICENSE":
            start, end = (start if end > now else now), max(now, end) + timedelta(days=days)
        else:
            days = previous["authorization_days"]
        password = request.get("password") if action == "RESET_PASSWORD" else credentials["request"].get("password")
        signed_request = {k: v for k, v in request.items() if not k.startswith("current_")
                          and k not in ("credential_authorization_json", "machine_id")}
        signed_request["password"] = validate_password_record(password)
        signed_request["display_name"] = credentials["request"].get("display_name", "")
    else:
        if latest is None or latest.get("format") == FORMAT:
            raise ValueError("旧版更新申请缺少匹配的原签发历史，请使用新版客户端生成带签名证明的申请")
        previous = verified_proof(json.dumps(latest, ensure_ascii=False), key, request["username"])
        role, registered = previous["role"], previous["registered_at_bjt"]
        start, end = validate_window(previous["authorization_start_utc"], previous["authorization_end_utc"], check_time=False)
        for name in ("role", "registered_at_bjt", "authorization_days", "authorization_start_utc",
                     "authorization_end_utc", "authorization_start_bjt", "authorization_end_bjt"):
            signed_request["current_" + name] = previous[name]
        if action == "EXTEND_LICENSE":
            start = max(now, end)
            end = start + timedelta(days=days)
        else:
            days = previous["authorization_days"]
    if role not in ("USER", "ADMIN") or type(days) is not int or not 1 <= days <= 3650:
        raise ValueError("账号角色或授权天数无效")
    payload = {"authorization_id": str(uuid.uuid4()), "request": signed_request,
               "role": role, "authorization_days": days, "authorized_at_utc": stamp(now),
               "authorized_at_bjt": bjt(now), "registered_at_bjt": registered,
               "authorization_start_utc": stamp(start), "authorization_end_utc": stamp(end),
               "authorization_start_bjt": bjt(start), "authorization_end_bjt": bjt(end)}
    if portable:
        payload.update(authorization_scope="ACCOUNT", account_id=account_id,
                       revision=revision, account_created_at_utc=created)
    return {"format": FORMAT if portable else AUTHORIZATION_FORMAT, "payload": payload,
            "signature": base64.b64encode(key.sign(canonical_json(payload))).decode("ascii")}
