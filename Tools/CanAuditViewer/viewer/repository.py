"""只读数据库仓库：由窗口调用，复用SQLCipher/DPAPI，不执行迁移或异常恢复。"""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from app.preferences.windows_secret import unprotect
from app.storage.secure_db import connect_database
from app.storage.trace_reader import task_detail
from app.storage.audit_recovery import read_envelope, unwrap_key

TABLES = {
    "upgrade_records": ("烧录记录", ("upgrade_id",)),
    "upgrade_computers": ("烧录电脑", ("upgrade_id",)),
    "connection_sessions": ("CAN连接会话", ("session_id",)),
    "trace_tasks": ("操作任务（含回滚/复位）", ("task_id",)),
    "upgrade_device_snapshots": ("设备快照", ("upgrade_id",)),
    "operation_events": ("会话事件", ("event_id",)),
    "trace_steps": ("执行步骤", ("task_id", "sequence")),
    "trace_chunks": ("报文块索引", ("task_id", "sequence")),
    "schema_versions": ("数据库版本", ("version",)),
}


def discover_databases():
    """仅枚举约定数据根目录的Local/Cloud账号库，不递归搜索整台电脑。"""
    base = Path(os.environ.get("CAN_UPGRADE_DATA_DIR") or
                str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "STM32CANUpgrade"))
    roots = [base / "audit_v2"]
    default = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "STM32CANUpgrade"
    roots.append(default / "audit_v2")
    paths = {p.resolve() for root in roots for edition in ("local", "cloud")
             for p in (root / edition).glob("*/audit.db") if p.is_file()}
    legacy = default / "data/upgrade_history.db"
    if legacy.is_file():
        paths.add(legacy.resolve())
    return sorted(paths, key=lambda p: str(p).casefold())


class AuditReader:
    """同Windows用户可打开其日志；不是密码绕过工具，不包含任何数据库写接口。"""

    def __init__(self, path, admin_private_key=None):
        """识别普通旧库或新加密库；缺失/损坏DPAPI密钥时失败，不创建替代密钥。"""
        self.path, self.scope, self.connection = Path(path).resolve(), None, None
        if not self.path.is_file():
            raise ValueError("数据库文件不存在")
        with self.path.open("rb") as stream:
            plaintext = stream.read(16) == b"SQLite format 3\0"
        key = None
        self.unlock_mode = "旧版明文库"
        if not plaintext:
            envelope = self.path.parent / "key.dpapi"
            owner = self.path.parent.name
            if envelope.is_file():
                try:
                    key = unprotect(envelope.read_bytes(), ("CAN-AUDIT-V2:" + owner).encode())
                    self.unlock_mode = "本机DPAPI解锁"
                except OSError:
                    pass  # 别人电脑的DPAPI不能在管理员电脑使用，改走公钥恢复封装。
            if key is None:
                recovery = self.path.parent / "key.admin.json"
                if admin_private_key is None:
                    raise ValueError("需要原Windows用户及key.dpapi，或加载管理员私钥读取跨机日志")
                if not recovery.is_file():
                    raise ValueError("缺少key.admin.json：请用户在原电脑运行新版客户端并登录一次，再复制完整账号目录")
                key = unwrap_key(read_envelope(recovery), owner, admin_private_key)
                self.unlock_mode = "管理员私钥跨机解锁"
            self.scope = SimpleNamespace(key=key, owner_id=owner, directory=self.path.parent)
        try:
            self.connection = connect_database(self.path, key, readonly=True)
            self.connection.execute("PRAGMA query_only=ON")
            present = {row[0] for row in self.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            self.tables = [table for table in TABLES if table in present]
            if not any(t in present for t in ("upgrade_records", "connection_sessions", "trace_tasks")):
                raise ValueError("这不是支持的CAN审计数据库")
            self.username = self._username()
        except Exception:
            self.close()
            raise

    def _username(self):
        """读取展示用账号，不以输入框内容选择或重建密钥。旧共享库明确标注。"""
        if self.scope is None:
            return "旧版明文共享库"
        for table, field in (("trace_tasks", "username"), ("connection_sessions", "operator_username")):
            if table in self.tables and field in self.columns(table):
                rows = self.connection.execute(
                    f'SELECT DISTINCT "{field}" FROM "{table}" WHERE "{field}" IS NOT NULL LIMIT 2').fetchall()
                if len(rows) == 1:
                    return str(rows[0][0])
        return "尚无账号记录"

    def columns(self, table):
        """表名只接受内部白名单；外部输入不能拼接为SQL结构。"""
        if table not in self.tables:
            raise ValueError("不支持的数据表")
        return [r[1] for r in self.connection.execute(f'PRAGMA table_info("{table}")')]

    def rows(self, table, page=1, keyword="", fixed=None, size=50):
        """按页读取全部列；筛选值绑定参数，避免把历史文件名作为SQL执行。"""
        columns = self.columns(table)
        terms, values = [], []
        for field, value in (fixed or {}).items():
            if field not in columns:
                raise ValueError("无效筛选字段")
            terms.append(f'"{field}"=?')
            values.append(value)
        if keyword.strip():
            # 对本页所属数据表全部列进行包含匹配，仍只返回当前页。
            terms.append("(" + " OR ".join(f'CAST("{c}" AS TEXT) LIKE ? ESCAPE \'\\\'' for c in columns) + ")")
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            values.extend(["%" + escaped + "%"] * len(columns))
        where = " WHERE " + " AND ".join(terms) if terms else ""
        total = self.connection.execute(f'SELECT count(*) FROM "{table}"' + where, values).fetchone()[0]
        pages = max(1, (total + size - 1) // size)
        page = max(1, min(int(page), pages))
        keys = TABLES[table][1]
        time_field = next((c for c in ("started_epoch_ms", "connected_epoch_ms", "occurred_epoch_ms", "started_at") if c in columns), None)
        order = ([time_field] if time_field else []) + list(keys)
        timeline = (table == "trace_steps" and "task_id" in (fixed or {})) or (
            table == "operation_events" and "session_id" in (fixed or {}))
        direction = "ASC" if timeline else "DESC"
        ordering = ",".join(f'"{c}" {direction}' for c in dict.fromkeys(order))
        cursor = self.connection.execute(f'SELECT * FROM "{table}"' + where +
            f" ORDER BY {ordering} LIMIT ? OFFSET ?", values + [size, (page-1)*size])
        return {"columns": columns, "rows": [dict(zip(columns, r)) for r in cursor],
                "total": total, "pages": pages, "page": page}

    def one(self, table, field, value):
        """按唯一编号读取关联字段，不修改历史快照；无该表时兼容旧库。"""
        if table not in self.tables:
            return None
        columns = self.columns(table)
        cursor = self.connection.execute(f'SELECT * FROM "{table}" WHERE "{field}"=?', (value,))
        row = cursor.fetchone()
        return dict(zip(columns, row)) if row else None

    def details(self, table, row):
        """将本次记录、设备快照、连接会话和任务关联起来；会话事件在独立分页表中读。"""
        task_id = row.get("task_id") or row.get("upgrade_id")
        if table == "connection_sessions":
            task_id = row.get("session_id")
        upgrade = self.one("upgrade_records", "upgrade_id", task_id) if task_id else None
        trace = self.one("trace_tasks", "task_id", task_id) if task_id else None
        context = json.loads(trace.get("context_json") or "{}") if trace else {}
        session_id = (upgrade or row).get("session_id") or context.get("session_id")
        if trace and trace["operation"] == "session":
            session_id = task_id
        data = {"当前表": table, "当前记录": row,
                "烧录记录": upgrade, "执行电脑": self.one("upgrade_computers", "upgrade_id", task_id),
                "设备快照": self.one("upgrade_device_snapshots", "upgrade_id", task_id),
                "连接会话": self.one("connection_sessions", "session_id", session_id) if session_id else None}
        message = "该记录没有CAN任务轨迹；旧报文不能补造"
        if trace:
            data["任务原始字段"] = trace
            try:
                data["完整任务"] = task_detail(self, task_id)
                message = ""
            except (ValueError, PermissionError) as exc:
                message = str(exc)
        return data, task_id if trace else None, session_id, message

    def close(self):
        """仅关闭读连接，不清理日志、不恢复RUNNING任务、不删除任何密钥。"""
        if self.connection is not None:
            self.connection.close()
            self.connection = None
