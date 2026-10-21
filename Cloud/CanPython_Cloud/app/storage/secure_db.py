"""数据库连接边界：新账号必须使用SQLCipher，只有显式旧库/测试允许普通SQLite。"""
from pathlib import Path
import sqlite3

def connect_database(path, key=None, *, readonly=False):
    """审计库和工作线程共同调用；密钥仅在内存中，不允许加密失败后退回明文。"""
    target = str(path) if str(path) == ":memory:" else Path(path).resolve().as_uri()
    if target != ":memory:":
        target += "?mode=ro" if readonly else "?mode=rwc"
    if key is None:
        return sqlite3.connect(target, uri=True, timeout=5)
    from sqlcipher3 import dbapi2
    if len(key) != 32:
        raise ValueError("日志密钥长度无效")
    db = dbapi2.connect(target, uri=True, timeout=5)
    try:
        db.execute("PRAGMA key=\"x'" + key.hex() + "'\"")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return db
    except Exception:
        db.close()
        raise
