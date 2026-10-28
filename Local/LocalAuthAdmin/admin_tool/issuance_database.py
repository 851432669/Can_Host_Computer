"""加密连接、自动备份和丢库保护；禁止明文降级或覆盖未知数据库。"""
import os
from pathlib import Path
import shutil
import uuid
from contextlib import closing
from app.storage.secure_db import connect_database
from .issuance_crypto import load_store_key, known_database, remember_database
from .issuance_migration import migrate_history
from .issuance_paths import legacy_candidates
from .issuance_schema import create_schema


def open_cipher(path, key, *, readonly=False):
    """SQLCipher必须可用；错误凭据或损坏只报错，不生成替代数据库。"""
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError("签发库密钥长度无效")
    if path.is_file():
        with path.open("rb") as stream:
            if stream.read(16) == b"SQLite format 3\0":
                raise ValueError("固定位置存在明文旧库，已保留；请使用受控迁移，禁止明文降级")
    try:
        db = connect_database(path, key, readonly=readonly)
        if not db.execute("PRAGMA cipher_version").fetchone():
            db.close()
            raise ValueError("缺少SQLCipher加密组件")
        return db
    except Exception as exc:
        raise ValueError("加密签发库无法解锁或已损坏，原文件保留，未创建空库") from exc


def backup_database(db, path, key):
    """在线一致性快照仍由SQLCipher加密；保留最近两份，不备份明文。"""
    directory = path.parent / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / (".backup-" + uuid.uuid4().hex + ".db")
    latest, previous = directory / "issued_authorizations.latest.db", directory / "issued_authorizations.previous.db"
    target = None
    try:
        target = open_cipher(temporary, key)
        db.backup(target)
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("加密备份完整性校验失败")
        target.close()
        target = None
        if latest.is_file():
            check = open_cipher(latest, key, readonly=True)
            check.close()
            shutil.copy2(latest, previous)
        os.replace(temporary, latest)
    finally:
        if target is not None:
            target.close()
        temporary.unlink(missing_ok=True)


def open_managed(path, *, key=None, old_paths=None):
    """固定库缺失先恢复加密备份；曾初始化而无备份时拒绝新建空库。"""
    key = key if key is not None else load_store_key()
    known = known_database(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    status = "SQLCipher加密签发库"
    if not path.exists():
        temporary = path.with_name(".initialize-" + uuid.uuid4().hex + ".db")
        db = None
        try:
            backup = path.parent / "backups/issued_authorizations.latest.db"
            if backup.is_file():
                with closing(open_cipher(backup, key, readonly=True)) as check:
                    check.execute("SELECT count(*) FROM issued_authorizations").fetchone()
                shutil.copy2(backup, temporary)
                status = "已自动恢复最近的加密备份，请核对最新签发记录"
            elif known:
                raise ValueError("原签发库丢失且没有加密备份，已停止签发，禁止静默创建空库")
            else:
                db = open_cipher(temporary, key)
                create_schema(db)
                status = migrate_history(db, legacy_candidates() if old_paths is None else old_paths, key)
                db.close()
                db = None
            try:
                os.link(temporary, path)  # 并发初始化不得覆盖另一进程已经创建的库。
            except FileExistsError:
                pass
        finally:
            if db is not None:
                db.close()
            temporary.unlink(missing_ok=True)
    db = open_cipher(path, key)
    try:
        create_schema(db)
        remember_database(path)
        return db, key, status
    except Exception:
        db.close()
        raise
