"""账号专属库装配和只读旧历史兼容；不迁移、不回填、不改写旧数据。"""
import logging
import sqlite3
from .secure_db import connect_database
from .account_lock import acquire_lock

def initialize_scoped_audit(store, scope):
    """生产GUI唯一入口；加密库不可写就拒绝启动审计，绝不回退临时明文库。"""
    store.path = scope.directory / "audit.db"
    store._writer_lock = acquire_lock(scope.directory)
    store.log_path = scope.directory / "encrypted-events"
    store.logger = logging.getLogger("can_audit." + scope.owner_id)
    # 业务详情只进入加密库，不向原共享app.log再次写入账号/UID/故障明文。
    store.logger.handlers = [logging.NullHandler()]
    store.logger.propagate = False
    store.connection = None
    try:
        store.connection = connect_database(store.path, scope.key)
        store.connection.execute("PRAGMA foreign_keys=ON")
        store.connection.execute("PRAGMA journal_mode=WAL")
        store._create_schema()
        store._recover_interrupted_records()
        from .connection_trace import archive_connection
        for (session_id,) in store.connection.execute("""SELECT s.session_id FROM connection_sessions s
                WHERE s.disconnected_epoch_ms IS NOT NULL AND NOT EXISTS(
                SELECT 1 FROM trace_tasks t WHERE t.task_id=s.session_id)""").fetchall():
            archive_connection(store, session_id)
        store.connection.execute("""UPDATE trace_tasks SET result='INTERRUPTED',
            complete=0,capture_error='上次运行异常结束，可能缺少末尾轨迹'
            WHERE result='RUNNING'""")
        store.connection.execute("""UPDATE trace_tasks SET frame_count=(
            SELECT COALESCE(SUM(frame_count),0) FROM trace_chunks c WHERE c.task_id=trace_tasks.task_id)
            WHERE result='INTERRUPTED'""")
        store.connection.commit()
        from .trace_policy import cleanup_traces
        cleanup_traces(store)
    except Exception:
        if store.connection is not None:
            store.connection.close()
        store._writer_lock.close()
        raise

def combined_history(store, username, **filters):
    """两版统一按账号筛选；旧记录通过mode=ro访问，最多合并当前页所需行数。"""
    query = dict(filters, operator_username=username)
    if store.scope is None:
        return store._query_current_usage_logs(**query)
    if username.casefold() != store.scope.username.casefold():
        raise PermissionError("不能查询其他账号的记录")
    page = max(1, int(filters.get("page", 1)))
    size = max(1, min(int(filters.get("page_size", 20)), 200))
    needed = page * size
    def collect(source):
        """只获取到目标页为止，SQL查询仍然分页，不扫描全部轨迹。"""
        values, number = [], 1
        while True:
            result = source._query_current_usage_logs(**dict(query, page=number, page_size=200))
            values.extend(result["rows"])
            if number >= result["total_pages"] or len(values) >= needed:
                return values, result["total"]
            number += 1
    values, total = collect(store)
    from .audit import default_database_path
    legacy_path = default_database_path()
    if legacy_path.is_file() and legacy_path.resolve() != store.path.resolve():
        legacy = object.__new__(type(store))
        legacy.scope = None
        legacy.connection = connect_database(legacy_path, readonly=True)
        try:
            old, count = collect(legacy)
            for item in old:
                item["legacy"] = True
            values.extend(old)
            total += count
        except sqlite3.Error:
            # 更旧schema不在读取时做迁移；保留原文件，可由旧版/数据库工具查看。
            pass
        finally:
            legacy.connection.close()
    pages = max(1, (total+size-1)//size)
    page = min(page, pages)
    values.sort(key=lambda row: (row["time"], row["upgrade_id"]), reverse=True)
    return {"rows": values[(page-1)*size:page*size], "total": total,
            "page": page, "page_size": size, "total_pages": pages}
