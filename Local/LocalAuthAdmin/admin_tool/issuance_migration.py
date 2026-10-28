"""只读旧账本迁移：核验管理员签名后写入新加密库，原文件不改动。"""
import json
import sqlite3
from contextlib import closing
from .issuance_schema import create_schema, record_values
from app.auth.crypto import AUTHORIZATION_FORMAT, verify_authorization
from app.auth.account_grant import FORMAT
from app.storage.secure_db import connect_database


def verified_history(path, key=None):
    """不执行旧库DDL；仅读取并验证签发记录里的签名文件。"""
    with path.open("rb") as stream:
        plain = stream.read(16) == b"SQLite format 3\0"
    if not plain and key is None:
        raise ValueError("原加密库需要匹配管理员凭据，未按明文打开")
    try:
        connection = (sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) if plain
                      else connect_database(path, key, readonly=True))
    except Exception as exc:
        raise ValueError("原签发记录库无法解锁，文件保留，未创建替代空库") from exc
    with closing(connection) as old:
        if old.execute("SELECT 1 FROM issued_authorizations WHERE typeof(authorization_json)!='text' "
                       "OR length(CAST(authorization_json AS BLOB)) > 1048576 LIMIT 1").fetchone():
            raise ValueError("旧签发记录超过授权大小上限或类型无效，未迁移")
        rows = old.execute("SELECT authorization_json FROM issued_authorizations ORDER BY rowid").fetchall()
    documents = []
    for row in rows:
        document = json.loads(row[0])
        if document.get("format") not in (AUTHORIZATION_FORMAT, FORMAT):
            raise ValueError("旧签发记录格式无效，未迁移或改写原库")
        verify_authorization(document["payload"], document["signature"])
        record_values(document)  # 完整字段在写入前检查。
        documents.append(document)
    return documents


def migrate_history(db, paths, key=None):
    """相同历史只迁移一次；不同账本不静默拼接，保留原库供管理员核对。"""
    selected, identity, origin = [], None, None
    for path in paths:
        documents = verified_history(path, key)
        if not documents:
            continue
        signature = sorted(json.dumps(d, sort_keys=True, ensure_ascii=False) for d in documents)
        if identity is not None and signature != identity:
            raise ValueError("检测到多份不同的旧签发历史，未自动合并，请管理员核对原库")
        selected, identity, origin = documents, signature, path
    if selected:
        db.executemany("INSERT INTO issued_authorizations VALUES(" + ",".join("?" * 19) + ")",
                       [record_values(d) for d in selected])
        db.commit()
        create_schema(db)
        return f"已迁移{len(selected)}条原签发记录，原库保留：{origin}"
    return "已初始化SQLCipher加密签发库"
