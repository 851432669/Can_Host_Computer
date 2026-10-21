"""详细轨迹保留与容量策略；摘要长期保留，未补传成功的云端轨迹不自动删除。"""
import os
from pathlib import Path
import time
import uuid

def limit_bytes():
    """默认每账号512MiB轨迹上限，可通过环境变量调整，至少1MiB。"""
    return max(1, int(os.environ.get("CAN_AUDIT_TRACE_LIMIT_MB", "512"))) * 1024 * 1024

def cleanup_traces(store):
    """只清理本账号超龄详细块，不修改固件、UID、用户、结果等历史事实。"""
    now = time.time()
    success = max(1, int(os.environ.get("CAN_AUDIT_SUCCESS_DAYS", "30"))) * 86400
    failed = max(1, int(os.environ.get("CAN_AUDIT_FAILED_DAYS", "180"))) * 86400
    rows = store.connection.execute("""SELECT task_id FROM trace_tasks
        WHERE details_purged=0 AND result<>'RUNNING'
        AND (result='SUCCESS' AND started_at<? OR result<>'SUCCESS' AND started_at<?)
        AND (?=0 OR synced=1)""", (now-success, now-failed,
                int(store.scope.namespace.startswith("cloud:")))).fetchall()
    base = (Path(store.path).parent / "traces").resolve()
    for (task_id,) in rows:
        try:
            uuid.UUID(task_id)
        except ValueError:
            continue
        target = (base / task_id).resolve()
        if not target.is_relative_to(base) or target == base:
            continue
        if target.is_dir():
            for path in target.glob("*.enc"):
                if path.resolve().parent != target:
                    raise ValueError("轨迹清理路径超出账号目录")
                path.unlink()
            if not any(target.iterdir()):
                target.rmdir()
        store.connection.execute("DELETE FROM trace_chunks WHERE task_id=?", (task_id,))
        store.connection.execute("UPDATE trace_tasks SET details_purged=1 WHERE task_id=?", (task_id,))
    store.connection.commit()

def check_budget(db):
    """操作开始前检查；空间不足拒绝下一次操作，不静默丢弃尚未补传的记录。"""
    used = db.execute("SELECT COALESCE(SUM(stored_bytes),0) FROM trace_chunks").fetchone()[0]
    if used >= limit_bytes():
        raise ValueError("详细日志空间已达上限，请先完成云端同步或备份清理，再执行操作。")
    return int(used)
