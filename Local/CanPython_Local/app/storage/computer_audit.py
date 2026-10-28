"""每次烧录的来源电脑快照；初始化只建表，绝不猜测旧记录的执行电脑。"""
from ..security.computer_identity import computer_public_id


def ensure_computer_schema(db):
    """由审计建表入口调用，新增独立关联表，保持旧数据库字段兼容。"""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS upgrade_computers (
            upgrade_id TEXT PRIMARY KEY REFERENCES upgrade_records(upgrade_id),
            computer_id TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS immutable_upgrade_computer
        BEFORE UPDATE ON upgrade_computers
        BEGIN SELECT RAISE(ABORT, 'upgrade computer snapshots are immutable'); END;
    """)


def record_computer(db, upgrade_id, computer_id=None):
    """在烧录记录事务中调用；来源取自当前执行上下文，不从授权文件取值。"""
    value = computer_id if computer_id is not None else computer_public_id()
    if not isinstance(value, str) or not value.strip():
        raise ValueError("无法取得本次执行电脑ID，未开始烧录")
    db.execute("INSERT INTO upgrade_computers(upgrade_id,computer_id) VALUES(?,?)",
               (upgrade_id, value))
