"""SQLite Outbox：业务事件先落盘，再尝试上传。"""

import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from ..storage.secure_db import connect_database


def default_outbox_path() -> Path:
    """处理default outbox path对应的业务流程。"""
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    base = Path(override) if override else Path(
        os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    ) / "STM32CANUpgrade"
    return base / "cloud_sync" / "outbox.db"


class CloudOutbox:
    """封装 CloudOutbox 相关状态与操作。"""
    def __init__(self, path: Path | None = None, *, scope=None):
        """初始化 CloudOutbox，保存依赖并建立默认状态。"""
        self.scope = scope
        self.path = scope.directory / "outbox.db" if scope else path or default_outbox_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = connect_database(self.path, scope.key if scope else None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS cloud_outbox (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                created_at_utc TEXT NOT NULL,
                synced_at_utc TEXT
            )
        """)
        self.db.commit()
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(cloud_outbox)")}
        if "next_attempt_epoch" not in columns:
            self.db.execute("ALTER TABLE cloud_outbox ADD COLUMN next_attempt_epoch REAL NOT NULL DEFAULT 0")
            self.db.commit()

    @staticmethod
    def _now() -> str:
        """执行now内部辅助逻辑。"""
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def enqueue(self, event_id: str, event_type: str, payload: dict) -> None:
        """相同 event_id 重复入队不会覆盖第一份业务事实。"""
        self.db.execute(
            """INSERT OR IGNORE INTO cloud_outbox(
               event_id,event_type,payload_json,created_at_utc)
               VALUES(?,?,?,?)""",
            (event_id, event_type, json.dumps(payload, ensure_ascii=False), self._now()),
        )
        self.db.commit()

    def pending(self, limit: int = 50) -> list[dict]:
        """查询并返回pending相关数据或处理结果。"""
        rows = self.db.execute(
            """SELECT event_id,event_type,payload_json,status,attempts,last_error,created_at_utc,synced_at_utc
               FROM cloud_outbox WHERE status='PENDING' AND next_attempt_epoch<=?
               ORDER BY CASE WHEN event_type='FLASH_RECORD' THEN 0 ELSE 1 END,created_at_utc LIMIT ?""",
            (time.time(), limit),
        ).fetchall()
        columns = ("event_id","event_type","payload_json","status","attempts",
                   "last_error","created_at_utc","synced_at_utc")
        return [{**dict(zip(columns, row)), "payload": json.loads(row[2])} for row in rows]

    def enqueue_many(self, events):
        """恢复积压时一次事务写入至多400个引用/摘要，不在GUI逐条fsync。"""
        now = self._now()
        self.db.executemany("""INSERT OR IGNORE INTO cloud_outbox(
            event_id,event_type,payload_json,created_at_utc) VALUES(?,?,?,?)""",
            [(identifier,kind,json.dumps(payload,ensure_ascii=False),now)
             for identifier,kind,payload in events])
        self.db.commit()

    def mark_synced(self, event_id: str) -> None:
        """标记一条待上传记录已经同步成功。"""
        self.db.execute(
            "UPDATE cloud_outbox SET status='SYNCED',synced_at_utc=?,payload_json='{}' WHERE event_id=?",
            (self._now(), event_id),
        )
        self.db.commit()

    def mark_failed(self, event_id: str, error: str) -> None:
        """记录同步失败原因并安排后续重试。"""
        row = self.db.execute("SELECT attempts FROM cloud_outbox WHERE event_id=?", (event_id,)).fetchone()
        delay = min(900, 5 * 2**min(int(row[0]) if row else 0, 8))
        self.db.execute(
            "UPDATE cloud_outbox SET attempts=attempts+1,last_error=?,next_attempt_epoch=? WHERE event_id=?",
            (error[:1000], time.time()+delay, event_id),
        )
        self.db.commit()

    def close(self) -> None:
        """释放当前对象持有的连接和运行资源。"""
        self.db.close()

