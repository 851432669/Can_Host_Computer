"""SQLite Outbox：业务事件先落盘，再尝试上传。"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def default_outbox_path() -> Path:
    """处理default outbox path对应的业务流程。"""
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    base = Path(override) if override else Path(
        os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    ) / "STM32CANUpgrade"
    return base / "cloud_sync" / "outbox.db"


class CloudOutbox:
    """封装 CloudOutbox 相关状态与操作。"""
    def __init__(self, path: Path | None = None):
        """初始化 CloudOutbox，保存依赖并建立默认状态。"""
        self.path = path or default_outbox_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=5)
        self.db.row_factory = sqlite3.Row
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
            "SELECT * FROM cloud_outbox WHERE status='PENDING' ORDER BY created_at_utc LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {**dict(row), "payload": json.loads(row["payload_json"])} for row in rows
        ]

    def mark_synced(self, event_id: str) -> None:
        """标记一条待上传记录已经同步成功。"""
        self.db.execute(
            "UPDATE cloud_outbox SET status='SYNCED',synced_at_utc=? WHERE event_id=?",
            (self._now(), event_id),
        )
        self.db.commit()

    def mark_failed(self, event_id: str, error: str) -> None:
        """记录同步失败原因并安排后续重试。"""
        self.db.execute(
            "UPDATE cloud_outbox SET attempts=attempts+1,last_error=? WHERE event_id=?",
            (error[:1000], event_id),
        )
        self.db.commit()

    def close(self) -> None:
        """释放当前对象持有的连接和运行资源。"""
        self.db.close()

