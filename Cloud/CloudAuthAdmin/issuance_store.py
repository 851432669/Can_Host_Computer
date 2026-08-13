"""管理员签发记录、历史账号迁移和注册账号唯一性存储。"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path


def default_issuance_database_path() -> Path:
    """返回管理员签发数据库路径，支持测试环境覆盖。"""
    override = os.environ.get("CAN_AUTH_ADMIN_DATA_DIR")
    if override:
        return Path(override) / "issued_authorizations.db"
    admin_home = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent
    )
    return admin_home / "data" / "issued_authorizations.db"


class IssuanceStore:
    """集中维护签发历史，并用不区分大小写的主键保证注册账号唯一。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_issuance_database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=5.0)
        self.connection.row_factory = sqlite3.Row
        self._create_schema()

    def _create_schema(self) -> None:
        """建立签发历史和账号索引，并把旧版注册记录迁移到唯一索引。"""
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS issued_authorizations (
            authorization_id TEXT PRIMARY KEY,
            request_id TEXT NOT NULL,
            action TEXT NOT NULL,
            username TEXT NOT NULL,
            display_name TEXT,
            role TEXT NOT NULL,
            machine_id TEXT NOT NULL,
            request_created_at_utc TEXT NOT NULL,
            registered_at_bjt TEXT,
            authorized_at_utc TEXT NOT NULL,
            authorized_at_bjt TEXT NOT NULL,
            authorization_days INTEGER NOT NULL,
            authorization_start_utc TEXT NOT NULL,
            authorization_end_utc TEXT NOT NULL,
            authorization_start_bjt TEXT NOT NULL,
            authorization_end_bjt TEXT NOT NULL,
            password_algorithm TEXT,
            password_hash TEXT,
            authorization_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS registered_accounts (
            username TEXT PRIMARY KEY COLLATE NOCASE,
            authorization_id TEXT NOT NULL UNIQUE,
            machine_id TEXT NOT NULL,
            registered_at_utc TEXT NOT NULL
        );
        """)
        # 兼容已经存在的签发数据库。若旧数据本身有同名账号，保留最早登记的一条，
        # 后续所有同名REGISTER签发都会被唯一主键拒绝。
        self.connection.execute("""
            INSERT OR IGNORE INTO registered_accounts(
                username, authorization_id, machine_id, registered_at_utc)
            SELECT username, authorization_id, machine_id, authorized_at_utc
            FROM issued_authorizations
            WHERE UPPER(action)='REGISTER'
            ORDER BY rowid ASC
        """)
        self.connection.commit()

    def registered_account(self, username: str):
        """按账号名查询原始注册记录，SQLite的NOCASE规则忽略英文大小写。"""
        return self.connection.execute(
            "SELECT * FROM registered_accounts WHERE username=?",
            (username.strip(),),
        ).fetchone()

    def ensure_registration_available(self, username: str) -> None:
        """注册账号已存在时给管理员明确提示，避免跨电脑重复签发。"""
        existing = self.registered_account(username)
        if existing is not None:
            raise ValueError(
                f"账号“{username.strip()}”已经注册，不能重复签发。\n"
                f"原注册电脑ID：{existing['machine_id']}"
            )

    def record_issuance(self, document: dict[str, object]) -> None:
        """在一个事务内写入账号唯一索引和完整签发历史。"""
        payload = document["payload"]
        request = payload["request"]
        password = request.get("password") if isinstance(request, dict) else None
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            if str(request["action"]).upper() == "REGISTER":
                self.connection.execute(
                    """INSERT INTO registered_accounts(
                       username, authorization_id, machine_id, registered_at_utc)
                       VALUES(?, ?, ?, ?)""",
                    (
                        request["username"], payload["authorization_id"],
                        request["machine_id"], payload["authorized_at_utc"],
                    ),
                )
            self.connection.execute(
                """INSERT INTO issued_authorizations VALUES(
                   ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    payload["authorization_id"], request["request_id"],
                    request["action"], request["username"],
                    request.get("display_name", ""), payload["role"],
                    request["machine_id"], request["created_at_utc"],
                    payload["registered_at_bjt"], payload["authorized_at_utc"],
                    payload["authorized_at_bjt"], payload["authorization_days"],
                    payload["authorization_start_utc"],
                    payload["authorization_end_utc"],
                    payload["authorization_start_bjt"],
                    payload["authorization_end_bjt"],
                    password.get("algorithm") if isinstance(password, dict) else None,
                    password.get("hash") if isinstance(password, dict) else None,
                    json.dumps(document, ensure_ascii=False),
                ),
            )
            self.connection.commit()
        except sqlite3.IntegrityError as exc:
            self.connection.rollback()
            if str(request["action"]).upper() == "REGISTER":
                self.ensure_registration_available(str(request["username"]))
            raise ValueError("该授权记录已经签发，不能重复写入") from exc
        except Exception:
            self.connection.rollback()
            raise

    def remove_issuance(self, authorization_id: str) -> None:
        """授权文件落盘失败时回滚刚创建的签发记录和账号占位。"""
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            self.connection.execute(
                "DELETE FROM registered_accounts WHERE authorization_id=?",
                (authorization_id,),
            )
            self.connection.execute(
                "DELETE FROM issued_authorizations WHERE authorization_id=?",
                (authorization_id,),
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def close(self) -> None:
        """释放管理员数据库连接。"""
        self.connection.close()
