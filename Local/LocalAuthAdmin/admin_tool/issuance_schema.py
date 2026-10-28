"""签发库结构与参数映射；加密库初始化和旧库迁移共用同一份定义。"""
import json

COLUMNS = ("authorization_id", "request_id", "action", "username", "display_name", "role", "machine_id",
    "request_created_at_utc", "registered_at_bjt", "authorized_at_utc", "authorized_at_bjt",
    "authorization_days", "authorization_start_utc", "authorization_end_utc",
    "authorization_start_bjt", "authorization_end_bjt", "password_algorithm", "password_hash", "authorization_json")


def create_schema(db):
    """只创建账本表与唯一索引，不改变已有签名内容。"""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS issued_authorizations (
            authorization_id TEXT PRIMARY KEY, request_id TEXT NOT NULL, action TEXT NOT NULL,
            username TEXT NOT NULL, display_name TEXT, role TEXT NOT NULL, machine_id TEXT NOT NULL,
            request_created_at_utc TEXT NOT NULL, registered_at_bjt TEXT, authorized_at_utc TEXT NOT NULL,
            authorized_at_bjt TEXT NOT NULL, authorization_days INTEGER NOT NULL,
            authorization_start_utc TEXT NOT NULL, authorization_end_utc TEXT NOT NULL,
            authorization_start_bjt TEXT NOT NULL, authorization_end_bjt TEXT NOT NULL,
            password_algorithm TEXT, password_hash TEXT, authorization_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS registered_accounts (
            username TEXT PRIMARY KEY COLLATE NOCASE, authorization_id TEXT NOT NULL UNIQUE,
            machine_id TEXT NOT NULL, registered_at_utc TEXT NOT NULL);
    """)
    db.execute("""INSERT OR IGNORE INTO registered_accounts
        SELECT username, authorization_id, machine_id, authorized_at_utc FROM issued_authorizations
        WHERE UPPER(action)='REGISTER' ORDER BY rowid ASC""")
    db.commit()


def record_values(document):
    """密码只保存派生值和完整签名证明，外层SQLCipher加密全部字段。"""
    p, r = document["payload"], document["payload"]["request"]
    password = r.get("password") or {}
    return (p["authorization_id"], r["request_id"], r["action"], r["username"], r.get("display_name", ""),
        p["role"], r.get("machine_id", ""), r["created_at_utc"], p["registered_at_bjt"], p["authorized_at_utc"],
        p["authorized_at_bjt"], p["authorization_days"], p["authorization_start_utc"], p["authorization_end_utc"],
        p["authorization_start_bjt"], p["authorization_end_bjt"], password.get("algorithm"), password.get("hash"),
        json.dumps(document, ensure_ascii=False))
