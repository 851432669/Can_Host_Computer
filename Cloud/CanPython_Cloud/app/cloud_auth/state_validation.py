"""授权状态读取边界：状态库只是缓存，服务器签名才是权限依据。"""
import json


def validate_state(payload, account, machine_id):
    """状态索引调用；校验归属与字段类型，拒绝跨账号替换或非法状态。"""
    if (not account or not isinstance(payload, dict)
            or str(payload.get("username", "")).strip().casefold() != account
            or (payload.get("machine_id") != machine_id and not (
                payload.get("authorization_scope") == "ACCOUNT" and payload.get("machine_id") == ""))
            or type(payload.get("authorization_generation")) is not int
            or payload["authorization_generation"] < 0
            or payload.get("status") not in ("ACTIVE", "REVOKED")
            or (payload.get("license_id") is not None
                and not isinstance(payload["license_id"], str))):
        raise ValueError("服务器授权状态内容或归属无效")
    return payload


def read_signed_row(row, verify, account, machine_id, *, check_cache=True):
    """apply/require_current 共用；每次读取重验签名，离线时再核对所有派生缓存字段。"""
    if row is None:
        return None
    try:
        payload = validate_state(verify(json.loads(row[4])), account, machine_id)
        expected = (payload["machine_id"], payload["authorization_generation"],
                    payload.get("license_id"), payload["status"])
        if check_cache and tuple(row[:4]) != expected:
            raise ValueError("缓存与签名内容不一致")
        return payload
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("本机授权状态校验失败，请在线登录或联系管理员恢复，不能使用被修改的缓存") from exc
