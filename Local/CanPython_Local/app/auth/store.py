"""本地授权账号SQLite存储。密码只保存PBKDF2派生值，不保存明文。"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from pathlib import Path


def default_auth_database_path() -> Path:
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    if override:
        return Path(override) / "local_auth.db"
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return base / "STM32CANUpgrade" / "data" / "local_auth.db"


class LocalAuthStore:
    """保存已授权账号、待签发申请和已经消费的授权编号。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_auth_database_path()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.path = Path(tempfile.gettempdir()) / "STM32CANUpgrade" / "data" / "local_auth.db"
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=5.0)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS local_users (
            username TEXT PRIMARY KEY COLLATE NOCASE,
            display_name TEXT,
            machine_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'USER',
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            password_iterations INTEGER NOT NULL,
            authorization_json TEXT NOT NULL,
            registered_at_utc TEXT,
            registered_at_bjt TEXT,
            authorized_at_utc TEXT,
            authorized_at_bjt TEXT,
            authorization_days INTEGER,
            authorization_start_utc TEXT,
            authorization_end_utc TEXT,
            authorization_start_bjt TEXT,
            authorization_end_bjt TEXT,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL,
            last_login_at_utc TEXT
        );
        CREATE TABLE IF NOT EXISTS pending_auth_requests (
            request_id TEXT PRIMARY KEY,
            action TEXT NOT NULL,
            username TEXT NOT NULL COLLATE NOCASE,
            request_digest TEXT NOT NULL,
            request_json TEXT NOT NULL,
            created_at_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS consumed_authorizations (
            authorization_id TEXT PRIMARY KEY,
            request_id TEXT NOT NULL,
            action TEXT NOT NULL,
            consumed_at_utc TEXT NOT NULL
        );
        """)
        # 兼容已经创建过的本地数据库，逐列补齐本次授权期限与角色字段。
        columns = {
            row[1] for row in self.connection.execute("PRAGMA table_info(local_users)")
        }
        migrations = {
            "grant_authorization_json": "TEXT",
            "role": "TEXT NOT NULL DEFAULT 'USER'",
            "registered_at_utc": "TEXT",
            "registered_at_bjt": "TEXT",
            "authorized_at_utc": "TEXT",
            "authorized_at_bjt": "TEXT",
            "authorization_days": "INTEGER",
            "authorization_start_utc": "TEXT",
            "authorization_end_utc": "TEXT",
            "authorization_start_bjt": "TEXT",
            "authorization_end_bjt": "TEXT",
        }
        for name, definition in migrations.items():
            if name not in columns:
                self.connection.execute(
                    f"ALTER TABLE local_users ADD COLUMN {name} {definition}"
                )
        self.connection.commit()

    def user(self, username: str):
        return self.connection.execute(
            "SELECT * FROM local_users WHERE username=?", (username,)
        ).fetchone()

    def save_pending(self, request: dict[str, object], digest: str) -> None:
        self.connection.execute(
            """INSERT INTO pending_auth_requests(
               request_id, action, username, request_digest, request_json, created_at_utc)
               VALUES(?, ?, ?, ?, ?, ?)
               ON CONFLICT(request_id) DO UPDATE SET request_digest=excluded.request_digest,
               request_json=excluded.request_json""",
            (
                request["request_id"], request["action"], request["username"], digest,
                json.dumps(request, ensure_ascii=False), request["created_at_utc"],
            ),
        )
        self.connection.commit()

    def pending(self, request_id: str):
        return self.connection.execute(
            "SELECT * FROM pending_auth_requests WHERE request_id=?", (request_id,)
        ).fetchone()

    def authorization_used(self, authorization_id: str) -> bool:
        return self.connection.execute(
            "SELECT 1 FROM consumed_authorizations WHERE authorization_id=?",
            (authorization_id,),
        ).fetchone() is not None

    def apply_authorization(
        self, authorization_id: str, request: dict[str, object],
        authorization_json: str, authorization: dict[str, object],
        consumed_at_utc: str,
    ) -> None:
        """服务层验签后事务化写入；任何失败都回滚，避免权限变更与消费记录脱节。"""
        with self.connection:
            self._apply_authorization(authorization_id, request, authorization_json,
                                      authorization, consumed_at_utc)

    def _apply_authorization(self, authorization_id, request, authorization_json,
                             authorization, consumed_at_utc):
        """仅由事务入口调用；分别保留密码签名和当前角色/期限的完整签名证据。"""
        action = str(request["action"])
        username = str(request["username"])
        if action in ("REGISTER", "RESET_PASSWORD"):
            password = request.get("password")
            if not isinstance(password, dict):
                raise ValueError("授权申请缺少密码派生信息")
            if action == "REGISTER":
                if self.user(username) is not None:
                    raise ValueError("该账号已经注册")
                self.connection.execute(
                    """INSERT INTO local_users(
                       username, display_name, machine_id, role,
                       password_salt, password_hash, password_iterations,
                       authorization_json, registered_at_utc, registered_at_bjt,
                       authorized_at_utc, authorized_at_bjt,
                       authorization_days, authorization_start_utc,
                       authorization_end_utc, authorization_start_bjt,
                       authorization_end_bjt, created_at_utc, updated_at_utc)
                       VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        username, request.get("display_name", ""), request["machine_id"],
                        authorization["role"], password["salt"], password["hash"],
                        password["iterations"], authorization_json, consumed_at_utc,
                        authorization["registered_at_bjt"], authorization["authorized_at_utc"],
                        authorization["authorized_at_bjt"], authorization["authorization_days"],
                        authorization["authorization_start_utc"],
                        authorization["authorization_end_utc"],
                        authorization["authorization_start_bjt"],
                        authorization["authorization_end_bjt"],
                        consumed_at_utc, consumed_at_utc,
                    ),
                )
            else:
                user = self.user(username)
                if user is None:
                    raise ValueError("本机不存在该账号，不能修改密码")
                self.connection.execute(
                    """UPDATE local_users SET password_salt=?, password_hash=?,
                       password_iterations=?, authorization_json=?, role=?,
                       authorized_at_utc=?, authorized_at_bjt=?, authorization_days=?,
                       authorization_start_utc=?, authorization_end_utc=?,
                       authorization_start_bjt=?, authorization_end_bjt=?, updated_at_utc=?
                       WHERE username=?""",
                    (
                        password["salt"], password["hash"], password["iterations"],
                        authorization_json, authorization["role"],
                        authorization["authorized_at_utc"],
                        authorization["authorized_at_bjt"],
                        authorization["authorization_days"],
                        authorization["authorization_start_utc"],
                        authorization["authorization_end_utc"],
                        authorization["authorization_start_bjt"],
                        authorization["authorization_end_bjt"],
                        consumed_at_utc, username,
                    ),
                )
        elif action == "EXTEND_LICENSE":
            user = self.user(username)
            if user is None:
                raise ValueError("本机不存在该账号，不能延长授权")
            self.connection.execute(
                """UPDATE local_users SET role=?, authorized_at_utc=?,
                   authorized_at_bjt=?, authorization_days=?,
                   authorization_start_utc=?, authorization_end_utc=?,
                   authorization_start_bjt=?, authorization_end_bjt=?, updated_at_utc=?
                   WHERE username=?""",
                (
                    authorization["role"], authorization["authorized_at_utc"],
                    authorization["authorized_at_bjt"], authorization["authorization_days"],
                    authorization["authorization_start_utc"],
                    authorization["authorization_end_utc"],
                    authorization["authorization_start_bjt"],
                    authorization["authorization_end_bjt"], consumed_at_utc, username,
                ),
            )
        elif action == "LOGIN":
            if self.user(username) is None:
                raise ValueError("本机不存在该账号，不能使用登录授权")
        else:
            raise ValueError("不支持的授权操作")

        if action in ("REGISTER", "RESET_PASSWORD", "EXTEND_LICENSE"):
            self.connection.execute("UPDATE local_users SET grant_authorization_json=? WHERE username=?",
                                    (authorization_json, username))
        self.connection.execute(
            """INSERT INTO consumed_authorizations(
               authorization_id, request_id, action, consumed_at_utc)
               VALUES(?, ?, ?, ?)""",
            (authorization_id, request["request_id"], action, consumed_at_utc),
        )
        self.connection.execute(
            "DELETE FROM pending_auth_requests WHERE request_id=?", (request["request_id"],)
        )

    def mark_login(self, username: str, now_utc: str) -> None:
        self.connection.execute(
            "UPDATE local_users SET last_login_at_utc=? WHERE username=?",
            (now_utc, username),
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()
