"""摘要补传成功标记，避免每次启动重新扫描全部历史烧录记录。"""
from ..storage.secure_db import connect_database

def upload_summary(scope, api, token, payload):
    """账号校验后上传；服务端幂等确认成功，才更新本机同步状态。"""
    if payload.get("operator_public_id") != scope.account_id:
        raise ValueError("记录原始账号与当前登录账号不一致")
    api.upload_flash_record(payload, token)
    db = connect_database(scope.directory / "audit.db", scope.key)
    try:
        db.execute("UPDATE upgrade_records SET cloud_synced=1 WHERE upgrade_id=?",
                   (payload["event_id"],))
        db.commit()
    finally:
        db.close()
