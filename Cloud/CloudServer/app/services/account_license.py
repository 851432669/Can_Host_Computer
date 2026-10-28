"""可携带的账号级许可证：服务器签名保护权限，账号密码负责登录。"""
import base64
import json
from cryptography.exceptions import InvalidSignature

MAGIC = b"CANACC02"
FORMAT = "STM32_CAN_CLOUD_ACCOUNT_LICENSE_V2"


def canonical(value):
    """服务器与客户端固定相同的签名编码，不依赖文件名或字段顺序。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def issue_account_license(payload, key):
    """仅服务器/临时测试调用；不含机器密钥或机器限制，文件须按账号资料保管。"""
    state = {"format": "STM32_CAN_AUTH_STATE_V1", "authorization_scope": "ACCOUNT",
             "user_id": payload["user_id"], "username": payload["username"], "machine_id": "",
             "authorization_generation": payload["authorization_generation"], "status": "ACTIVE",
             "license_id": payload["license_id"], "issued_at": payload["issued_at"]}
    envelope = {"payload": payload,
                "signature": base64.b64encode(key.sign(canonical(payload))).decode(),
                "authorization_state": {"payload": state,
                    "signature": base64.b64encode(key.sign(canonical(state))).decode()}}
    return MAGIC + canonical(envelope)


def decode_account_license(blob, key):
    """先验签和结构校验；有效期及最新代数由现有公共授权边界校验。"""
    try:
        if not isinstance(blob, bytes) or not blob.startswith(MAGIC) or len(blob) > 1024 * 1024:
            raise ValueError("format")
        envelope = json.loads(blob[len(MAGIC):])
        payload = envelope["payload"]
        key.verify(base64.b64decode(envelope["signature"], validate=True), canonical(payload))
        if (payload.get("format") != FORMAT or payload.get("authorization_scope") != "ACCOUNT"
                or payload.get("machine_id") not in (None, "")
                or payload.get("role") not in ("USER", "ADMIN")
                or not isinstance(payload.get("permissions"), list)
                or type(payload.get("authorization_generation")) is not int
                or payload["authorization_generation"] < 1):
            raise ValueError("payload")
        for name in ("user_id", "username", "license_id", "offline_password_hash", "not_before", "expires_at"):
            if not isinstance(payload.get(name), str) or not payload[name]:
                raise ValueError("fields")
        state = envelope["authorization_state"]
        signed = state["payload"]
        key.verify(base64.b64decode(state["signature"], validate=True), canonical(signed))
        expected = (payload["user_id"], payload["username"], payload["license_id"], payload["authorization_generation"])
        actual = tuple(signed.get(k) for k in ("user_id", "username", "license_id", "authorization_generation"))
        if (actual != expected or signed.get("authorization_scope") != "ACCOUNT"
                or signed.get("machine_id") != "" or signed.get("status") != "ACTIVE"
                or signed.get("format") != "STM32_CAN_AUTH_STATE_V1"):
            raise ValueError("state")
        return payload, state
    except (KeyError, TypeError, ValueError, AttributeError, InvalidSignature) as exc:
        raise ValueError("账号许可证格式或签名无效") from exc
