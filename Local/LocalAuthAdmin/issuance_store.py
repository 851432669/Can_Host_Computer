"""管理员签发记录、历史账号迁移和注册账号唯一性存储。"""

from __future__ import annotations

import json
from pathlib import Path
from sqlcipher3 import dbapi2 as sqlite3
from admin_tool.issuance_paths import default_database_path
from admin_tool.issuance_database import open_managed, backup_database
from admin_tool.issuance_schema import create_schema, record_values


def default_issuance_database_path() -> Path:
    """返回管理员签发数据库路径，支持测试环境覆盖。"""
    return default_database_path()


class IssuanceStore:
    """集中维护签发历史，并用不区分大小写的主键保证注册账号唯一。"""

    def __init__(self, path: Path | None = None, *, key=None, old_paths=None) -> None:
        sources = old_paths if old_paths is not None else ([] if path is not None else None)
        self.path = Path(path or default_issuance_database_path()).resolve()
        self.connection, self._key, self.storage_status = open_managed(self.path, key=key, old_paths=sources)
        self.connection.row_factory = sqlite3.Row
        self.backup_warning = ""
        self._backup()

    def _create_schema(self) -> None:
        """建立签发历史和账号索引，并把旧版注册记录迁移到唯一索引。"""
        create_schema(self.connection)

    def _backup(self):
        """备份错误不能伪装成签发事务失败；明确告知界面，原库和输出仍保留。"""
        try:
            backup_database(self.connection, self.path, self._key)
            self.backup_warning = ""
        except Exception:
            self.backup_warning = "加密备份失败，请检查数据目录权限和磁盘空间；主记录库仍保留"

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
                f"原授权范围：{existing['machine_id'] or '跨电脑共享账号'}"
            )

    def latest_authorization(self, username):
        """仅供签发更新使用：按实际登记顺序读取最近一次有效授权快照。"""
        rows = self.connection.execute(
            "SELECT authorization_json FROM issued_authorizations WHERE username=? COLLATE NOCASE "
            "ORDER BY rowid DESC", (username.strip(),))
        for row in rows:
            document = json.loads(row[0])
            if document["payload"]["request"]["action"] != "LOGIN" or document["format"] == "STM32_CAN_ACCOUNT_AUTHORIZATION_V2":
                return document
        return None

    def record_issuance(self, document: dict[str, object]) -> None:
        """在一个事务内写入账号唯一索引和完整签发历史。"""
        payload = document["payload"]
        request = payload["request"]
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            if str(request["action"]).upper() == "REGISTER":
                self.connection.execute(
                    """INSERT INTO registered_accounts(
                       username, authorization_id, machine_id, registered_at_utc)
                       VALUES(?, ?, ?, ?)""",
                    (
                        request["username"], payload["authorization_id"],
                        request.get("machine_id", ""), payload["authorized_at_utc"],
                    ),
                )
            self.connection.execute(
                """INSERT INTO issued_authorizations VALUES(
                   ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                record_values(document),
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
        self._backup()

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
        self._backup()

    def close(self) -> None:
        """释放管理员数据库连接。"""
        self.connection.close()
