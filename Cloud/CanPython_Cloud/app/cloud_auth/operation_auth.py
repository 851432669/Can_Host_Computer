"""云端设备操作复核：在线以服务器当前快照为准，离线重验许可证和签名状态。"""
from datetime import datetime, timezone
from ..security.operation_policy import check_role
from .api_client import CloudServerError
from ..security.authorization_time import parse_instant, validate_window


def validate_online_user(user, username, user_id=None):
    """登录/心跳/操作入口共用服务器快照边界，未知角色和非法期限不降级放行。"""
    if (not isinstance(user, dict) or not isinstance(user.get("username"), str)
            or user["username"].casefold() != username.casefold()
            or (user_id is not None and user.get("public_id") != user_id)):
        raise ValueError("服务器返回的账号身份不一致，请重新登录")
    if user.get("status", "ACTIVE") != "ACTIVE" or user.get("deleted_at"):
        raise ValueError("账号授权已中止")
    if user.get("role") not in ("DEVICE_ADMIN", "USER"):
        raise ValueError("服务器返回的设备账号权限无效")
    # 旧服务器允许开始时间为空；有值则严格校验，结束时间始终必须有效。
    start = user.get("authorization_starts_at")
    end = user.get("authorization_expires_at")
    now = datetime.now(timezone.utc)
    if start is None:
        if now >= parse_instant(end):
            raise ValueError("账号授权到期，请重新登录")
    else:
        validate_window(start, end, now=now, expired_message="账号授权到期，请重新登录")
    return "ADMIN" if user["role"] == "DEVICE_ADMIN" else "USER"


def register_session(service, session, credential=None):
    """认证服务在登录成功后登记对象和固定身份，不能自行构造会话绕过密码登录。"""
    identity = (session.username.casefold(), session.machine_id, session.user_id, session.login_mode)
    with service._operation_lock:
        service._operation_sessions[id(session)] = (session, identity, credential)
    return session


def authorize_operation(service, session, operation):
    """后台在打开 CAN 前调用；仅复核一次，不因中途掉线或到期打断已开始的烧录。"""
    with service._operation_lock:
        record = service._operation_sessions.get(id(session))
    identity = (session.username.casefold(), session.machine_id, session.user_id, session.login_mode)
    if not record or record[0] is not session or record[1] != identity:
        raise ValueError("登录会话无效，请重新登录")
    if session.machine_id != service.machine_id:
        raise ValueError("登录会话与当前电脑不一致，请重新登录")
    if session.login_mode == "OFFLINE":
        payload = service.licenses._decode(service.licenses.store.read_license(session.username))
        service.licenses.authorization_states.require_current(payload, service.machine_id)
        if (str(payload.get("username", "")).casefold() != identity[0]
                or str(payload.get("user_id") or "") != session.user_id
                or payload.get("offline_password_hash") != record[2]):
            raise ValueError("离线登录凭据已经更新，请重新登录")
        if "flash.execute" not in payload.get("permissions", []):
            raise ValueError("许可证不允许执行设备写操作")
        role = payload.get("role")
    elif session.login_mode == "ONLINE" and session.access_token:
        # 不依赖最多十秒前的心跳缓存；网络失败不能自动降级成离线授权。
        try:
            result = service.api.heartbeat(session.access_token, timeout_seconds=5)
        except CloudServerError as exc:
            if exc.code in ("AUTHORIZATION_EXPIRED", "USER_NOT_ACTIVE"):
                service._invalidate_local_authorization(
                    session.username, str(exc), exc.response.get("authorization_state"))
            raise
        user = result.get("user") or {}
        if (str(user.get("username", "")).casefold() != identity[0]
                or str(user.get("public_id") or "") != session.user_id):
            raise ValueError("服务器返回的账号身份不一致，请重新登录")
        if result.get("authorization_state"):
            state = result["authorization_state"]
            signed = service.licenses.authorization_states.verify(state)
            if (str(signed.get("username", "")).casefold() != identity[0]
                    or signed.get("user_id") != session.user_id):
                raise ValueError("服务器授权凭证与当前账号不一致")
            service.licenses.apply_authorization_state(state)
            if signed.get("status") != "ACTIVE":
                raise ValueError("账号授权已中止")
        role = validate_online_user(user, session.username, session.user_id)
    else:
        raise ValueError("在线登录会话已失效，请重新登录")
    check_role(role, operation)
    with service._operation_lock:
        if service._operation_sessions.get(id(session)) is not record:
            raise ValueError("登录会话已退出，请重新登录")
