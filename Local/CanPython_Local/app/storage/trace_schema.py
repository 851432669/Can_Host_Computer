"""轨迹表只追加，不触碰用户原来的会话、固件记录和设备快照。"""

def ensure_trace_schema(db):
    """审计库初始化调用；块文件与任务清单分离，崩溃后保留已提交块。"""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS trace_tasks(
        task_id TEXT PRIMARY KEY, operation TEXT NOT NULL, owner_id TEXT NOT NULL,
        username TEXT NOT NULL, started_at REAL NOT NULL, finished_at REAL,
        actual_seconds REAL, result TEXT NOT NULL DEFAULT 'RUNNING',
        failure_step TEXT, failure_reason TEXT, frame_count INTEGER NOT NULL DEFAULT 0,
        complete INTEGER NOT NULL DEFAULT 0, capture_error TEXT,
        context_json TEXT NOT NULL DEFAULT '{}', synced INTEGER NOT NULL DEFAULT 0,
        details_purged INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS trace_steps(
        task_id TEXT NOT NULL REFERENCES trace_tasks(task_id),
        sequence INTEGER NOT NULL, elapsed_us INTEGER NOT NULL,
        name TEXT NOT NULL, detail TEXT NOT NULL,
        PRIMARY KEY(task_id,sequence)
    );
    CREATE TABLE IF NOT EXISTS trace_chunks(
        task_id TEXT NOT NULL REFERENCES trace_tasks(task_id),
        sequence INTEGER NOT NULL, frame_count INTEGER NOT NULL, sha256 TEXT NOT NULL,
        stored_bytes INTEGER NOT NULL DEFAULT 0,
        stored_offset INTEGER NOT NULL DEFAULT 0,
        raw_sha256 TEXT NOT NULL,
        PRIMARY KEY(task_id,sequence)
    );
    """)
    db.commit()
