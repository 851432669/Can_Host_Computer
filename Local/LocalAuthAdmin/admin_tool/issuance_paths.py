"""数据库随程序目录保存；只选择程序安装目录，不提供独立DB选择。"""
import os
from pathlib import Path
import sys
from .issuance_crypto import known_database


def default_database_path():
    override = os.environ.get("CAN_AUTH_ADMIN_DATA_DIR")
    base = Path(override) if override else (Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1])
    return base.resolve() / "issued_authorizations.db"


def legacy_candidates():
    """只识别既有标准位置及安装器记录的旧位置，不扫描任意磁盘或用户文件。"""
    if os.environ.get("CAN_AUTH_ADMIN_DATA_DIR"):
        return []
    admin = Path(__file__).resolve().parents[1]
    paths = [admin / "data/issued_authorizations.db", admin / "dist/data/issued_authorizations.db"]
    previous = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "CanHostComputer/Admin/data/issued_authorizations.db"
    preferred = []
    if getattr(sys, "frozen", False):
        home = Path(sys.executable).resolve().parent
        paths.append(home / "data/issued_authorizations.db")
        hint = home / "legacy-issuance-path.txt"
        if hint.is_file() and hint.stat().st_size <= 4096:
            raw = hint.read_bytes()
            text = raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig")
            preferred.append(Path(text.strip()))
    # 优先上一安装位置的加密库，再兼容上一轮AppData加密库，避免拿更旧明文历史覆盖它。
    for source in preferred + [previous]:
        source = source.resolve()
        if source == default_database_path():
            continue
        if source.is_file() and not source.is_symlink():
            with source.open("rb") as stream:
                if stream.read(16) != b"SQLite format 3\0":
                    return [source]
            paths.append(source)
        else:
            backup = source.parent / "backups/issued_authorizations.latest.db"
            if backup.is_file() and not backup.is_symlink():
                return [backup]
            if known_database(source):
                raise ValueError("原安装位置的记录库及备份缺失，已停止迁移，禁止创建空库")
    return list(dict.fromkeys(p.resolve() for p in paths if p.is_file() and not p.is_symlink()))
