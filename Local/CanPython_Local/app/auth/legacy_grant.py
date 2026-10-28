"""旧canauth跨电脑安装：保留原签名和账号期限，不依赖原电脑的申请记录。"""
from .account_grant import validate_password_record, write_account_snapshot
from .signed_account import validated_account, validate_active_grant
from ..security.authorization_time import parse_instant


def install_legacy_shared(service, document):
    """服务层完成验签、格式/旧文件导入期限和消费记录检查后调用。"""
    payload = document["payload"]
    request = payload["request"]
    action, username = request["action"], request["username"]
    current = service.store.user(username)
    if current is not None:
        previous = validated_account(current, service.machine_id, check_time=False)
        if previous.get("authorization_scope") == "ACCOUNT":
            raise ValueError("账号已使用新版共享授权，请保留当前最新授权")
        if parse_instant(payload["authorized_at_utc"]) < parse_instant(previous["authorized_at_utc"]):
            raise ValueError("该旧授权早于当前授权，不能回退账号权限或密码")
    validate_active_grant(payload)
    if action in ("REGISTER", "RESET_PASSWORD"):
        validate_password_record(request.get("password"))
        if action == "REGISTER" and current is not None:
            raise ValueError("该账号已经注册，请直接使用账号密码登录")
        write_account_snapshot(service, document, created_at=payload["authorized_at_utc"],
                               machine_id=str(request.get("machine_id", "")))
    else:
        if current is None:
            raise ValueError("此旧授权不含密码凭据，请先导入原注册或改密canauth，再导入本文件")
        if action == "LOGIN":
            validated_account(current, service.machine_id)
        import json
        service.store.apply_authorization(payload["authorization_id"], request,
            json.dumps(document, ensure_ascii=False), payload, payload["authorized_at_utc"])
    # 跨电脑安装只建立账号；文件持有者仍须证明知道账号密码。
    return "IMPORT_ACCOUNT", None
