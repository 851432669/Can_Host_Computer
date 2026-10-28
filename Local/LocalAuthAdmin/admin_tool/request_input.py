"""统一打开/拖入入口：注册及延期申请直接加载，已签授权经验签后准备续期。"""
import json
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from .files import read_request
from .issuer import validate_request
from app.auth.crypto import AUTHORIZATION_FORMAT, REQUEST_FORMAT
from app.auth.account_grant import FORMAT
from app.auth.signed_account import signed_payload

PREVIEW_FIELDS = ("format", "request_id", "action", "username", "display_name", "created_at_utc",
    "authorization_scope", "machine_id", "current_role", "current_authorization_days",
    "current_authorization_start_utc", "current_authorization_end_utc")


def verified_document(document, username=None):
    """只用内置公钥，拖入预览不读取任何私钥；允许到期授权办理续期。"""
    payload = document.get("payload")
    if not isinstance(payload, dict):
        raise ValueError("授权文件缺少有效的签名内容")
    request = payload.get("request", {})
    if not isinstance(request, dict):
        raise ValueError("授权文件缺少有效申请内容")
    account = username if username is not None else str(request.get("username", ""))
    return signed_payload(json.dumps(document, ensure_ascii=False), account, str(request.get("machine_id", "")))


def extension_from_grant(document, store):
    """与账本最新记录一致才允许续期，旧授权不隐式导入账本或变成新注册。"""
    payload = verified_document(document)
    original = payload["request"]
    username = original["username"]
    latest = store.latest_authorization(username)
    if latest is None:
        raise ValueError("当前账本没有该账号的原签发记录，请沿用原账本或从客户端生成延期申请")
    if latest["payload"]["authorization_id"] != payload["authorization_id"]:
        raise ValueError("这不是该账号当前最新授权，请拖入最新授权或客户端生成的延期申请")
    request = {"format": REQUEST_FORMAT, "request_id": str(uuid.uuid4()), "action": "EXTEND_LICENSE",
        "username": username, "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "nonce": secrets.token_hex(16)}
    for field in ("role", "registered_at_bjt", "authorization_days", "authorization_start_utc",
                  "authorization_end_utc", "authorization_start_bjt", "authorization_end_bjt"):
        request["current_" + field] = payload[field]
    if document["format"] == FORMAT:
        proof = json.dumps(document, ensure_ascii=False)
        request.update(authorization_scope="ACCOUNT", current_authorization_json=proof,
            credential_authorization_json=proof, account_created_at_utc=payload["account_created_at_utc"])
    else:
        request["machine_id"] = original["machine_id"]  # 历史字段，不限制账号共享。
    return validate_request(request), payload["authorization_id"]


def load_input(path, store):
    """所有文件入口共用同一有界读取和校验；预览白名单不泄露密码派生值。"""
    document = read_request(path)
    if not isinstance(document, dict):
        raise ValueError("不是有效的CAN申请或授权文件")
    source_id = None
    if document.get("format") in (AUTHORIZATION_FORMAT, FORMAT):
        request, source_id = extension_from_grant(document, store)
    else:
        request = validate_request(document)
    if request["action"] == "REGISTER":
        store.ensure_registration_available(request["username"])
    preview = {k: request[k] for k in PREVIEW_FIELDS if k in request}
    if source_id:
        preview["原授权编号"] = source_id
        preview["操作说明"] = "延长现有账号授权；原角色和密码保留，点击签发后仍需确认"
    return request, preview, source_id


def suggested_output(path, *, renewal=False):
    """直接续期使用独立默认文件名，避免把原授权覆盖为新文件。"""
    source = Path(path)
    name = source.name
    for suffix in (".canauth.json", ".canreq.json", ".canauth", ".canreq", ".json"):
        if name.casefold().endswith(suffix):
            name = name[:-len(suffix)]
            break
    return source.with_name(name + ("_延期" if renewal else "") + ".canauth.json")
