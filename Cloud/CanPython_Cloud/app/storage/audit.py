"""SQLite本地连接会话和固件烧录审计记录。"""

from __future__ import annotations

import binascii
import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import sqlite3
import tempfile
import time
import uuid
from .secure_db import connect_database
from .scoped_audit import initialize_scoped_audit, combined_history
from .trace_schema import ensure_trace_schema
from .computer_audit import record_computer
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    # 正常由 main.py 作为 app.storage 包加载。
    from ..firmware_tools import firmware_trace_metadata
    from ..security.firmware_keys import firmware_key_id
    from .device_names import audit_device_name, ensure_device_name_column, historical_device_name
    from .flash_snapshot import ensure_flash_snapshot_schema
    from ..domain.version import format_version_code
except ImportError:  # 兼容直接执行 audit.py 的诊断场景
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.firmware_tools import firmware_trace_metadata
    from app.security.firmware_keys import firmware_key_id
    from app.storage.device_names import audit_device_name, ensure_device_name_column, historical_device_name
    from app.storage.flash_snapshot import ensure_flash_snapshot_schema
    from app.domain.version import format_version_code

BEIJING_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")
COMMAND_PATTERN = re.compile(r"命令\s*0x([0-9A-Fa-f]{2})")
STATUS_PATTERN = re.compile(r"状态码=0x([0-9A-Fa-f]{2})")


def _now() -> tuple[int, str]:
    """执行now内部辅助逻辑。"""
    current = datetime.now(BEIJING_TZ)
    return int(time.time() * 1000), current.isoformat(timespec="milliseconds")


def _display_bjt(value: str | None) -> str:
    """把数据库ISO时间转换为界面需要的“年月日 时分秒”。"""
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(BEIJING_TZ)
        return parsed.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        # 兼容用户已有数据库中可能存在的旧格式时间。
        return value.replace("T", " ").split("+")[0].split(".")[0]


def _cloud_utc_iso(value: str | None) -> str | None:
    """把本地保存的北京时间转换为云端协议统一使用的UTC时间。"""
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BEIJING_TZ)
    return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


def default_database_path() -> Path:
    """返回本地审计数据库的默认保存路径。"""
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    if override:
        return Path(override) / "upgrade_history.db"
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return base / "STM32CANUpgrade" / "data" / "upgrade_history.db"


def collect_firmware_audit(firmware_path: str) -> dict[str, object]:
    """收集固件和密钥指纹；绝不保存AES/HMAC密钥原文。"""
    path = Path(firmware_path)
    result: dict[str, object] = {
        "firmware_path": str(path.resolve()),
        "firmware_file_name": path.name,
        "firmware_file_format": path.suffix.lstrip(".").upper(),
    }
    try:
        result.update(firmware_trace_metadata(path))
    except Exception as exc:
        result["metadata_error"] = str(exc)
        try:
            raw = path.read_bytes()
            result.update({
                "firmware_file_size": len(raw),
                "firmware_sha256": hashlib.sha256(raw).hexdigest(),
                "firmware_crc32": binascii.crc32(raw) & 0xFFFFFFFF,
            })
        except OSError:
            pass
    # 密钥模块只提供同格式指纹；审计无需读取密钥文件，也不落库密钥原文。
    result["key_id"] = firmware_key_id()
    return result


class LocalAuditStore:
    """以一次CAN连接为会话，关联该连接期间的全部烧录记录。"""

    def __init__(self, path: Path | None = None, *, scope=None):
        self.scope = scope
        if scope is not None:
            initialize_scoped_audit(self, scope)
            return
        if path is None:
            raise ValueError("必须通过已登录账号打开日志库，不能创建共享明文日志")
        """初始化 LocalAuditStore，保存依赖并建立默认状态。"""
        self.path = path or default_database_path()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.path = Path(tempfile.gettempdir()) / "STM32CANUpgrade" / "data" / "upgrade_history.db"
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path = self.path.parent.parent / "logs" / "app.log"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger("stm32_can_upgrade")
        if not self.logger.handlers:
            try:
                handler = RotatingFileHandler(
                    self.log_path, maxBytes=2 * 1024 * 1024, backupCount=3,
                    encoding="utf-8",
                )
                handler.setFormatter(logging.Formatter(
                    "%(asctime)s %(levelname)s %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                ))
                self.logger.addHandler(handler)
            except OSError:
                # 日志只是辅助诊断；目录不可写时不能阻止离线CAN工具启动。
                self.logger.addHandler(logging.NullHandler())
            self.logger.setLevel(logging.INFO)
        try:
            self.connection = sqlite3.connect(self.path, timeout=5.0)
            self.connection.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error:
            # 极少数受限环境无法写入用户目录时，先保证CAN功能可启动；
            # 正常桌面环境仍使用上面的持久化SQLite文件。
            try:
                self.connection.close()
            except Exception:
                pass
            self.path = Path(":memory:")
            self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys=ON")
        try:
            self._create_schema()
            self._recover_interrupted_records()
        except sqlite3.Error:
            # 数据库文件存在但被设为只读时，建表/恢复阶段也可能失败。
            self.connection.close()
            self.path = Path(":memory:")
            self.connection = sqlite3.connect(":memory:")
            self.connection.execute("PRAGMA foreign_keys=ON")
            self._create_schema()
            self._recover_interrupted_records()

    def _create_schema(self) -> None:
        """创建或迁移本地审计数据库表结构。"""
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS schema_versions (
            version INTEGER PRIMARY KEY,
            applied_at_bjt TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS connection_sessions (
            session_id TEXT PRIMARY KEY,
            connected_epoch_ms INTEGER NOT NULL,
            connected_at_bjt TEXT NOT NULL,
            disconnected_epoch_ms INTEGER,
            disconnected_at_bjt TEXT,
            disconnect_reason TEXT,
            interface_name TEXT NOT NULL,
            backend TEXT NOT NULL,
            channel TEXT NOT NULL,
            bitrate INTEGER NOT NULL,
            adapter_info TEXT,
            stm32_uid TEXT,
            stm32_flash_kb INTEGER,
            hardware_major INTEGER,
            hardware_minor INTEGER,
            boot_version_code INTEGER,
            app_version_code INTEGER,
            mode_at_connect TEXT
            ,operator_username TEXT
        );
        CREATE TABLE IF NOT EXISTS upgrade_records (
            upgrade_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES connection_sessions(session_id),
            started_epoch_ms INTEGER NOT NULL,
            started_at_bjt TEXT NOT NULL,
            finished_epoch_ms INTEGER,
            finished_at_bjt TEXT,
            result TEXT NOT NULL,
            firmware_path TEXT,
            firmware_file_name TEXT,
            firmware_file_format TEXT,
            firmware_file_size INTEGER,
            firmware_sha256 TEXT,
            firmware_crc32 INTEGER,
            firmware_app_version_code INTEGER,
            key_id TEXT,
            failed_command_code INTEGER,
            failed_status_code INTEGER,
            failure_reason TEXT
            ,operator_username TEXT,
            duration_seconds REAL
        );
        CREATE TABLE IF NOT EXISTS operation_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT REFERENCES connection_sessions(session_id),
            occurred_epoch_ms INTEGER NOT NULL,
            occurred_at_bjt TEXT NOT NULL,
            event_type TEXT NOT NULL,
            details_json TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_upgrade_session
            ON upgrade_records(session_id, started_epoch_ms);
        CREATE INDEX IF NOT EXISTS idx_event_session
            ON operation_events(session_id, occurred_epoch_ms);
        """)
        # 兼容旧版SQLite文件，登录功能启用后补充操作账号快照。
        ensure_device_name_column(self.connection)
        ensure_flash_snapshot_schema(self.connection)
        ensure_trace_schema(self.connection)
        for table in ("connection_sessions", "upgrade_records"):
            columns = {
                row[1] for row in self.connection.execute(f"PRAGMA table_info({table})")
            }
            if "operator_username" not in columns:
                self.connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN operator_username TEXT"
                )
        upgrade_columns = {
            row[1] for row in self.connection.execute(
                "PRAGMA table_info(upgrade_records)"
            )
        }
        if "duration_seconds" not in upgrade_columns:
            self.connection.execute(
                "ALTER TABLE upgrade_records ADD COLUMN duration_seconds REAL"
            )
        if "cloud_synced" not in upgrade_columns:
            self.connection.execute(
                "ALTER TABLE upgrade_records ADD COLUMN cloud_synced INTEGER NOT NULL DEFAULT 0")
        epoch_ms, bjt = _now()
        del epoch_ms
        self.connection.execute(
            "INSERT OR IGNORE INTO schema_versions(version, applied_at_bjt) VALUES(1, ?)",
            (bjt,),
        )
        self.connection.execute(
            "INSERT OR IGNORE INTO schema_versions(version, applied_at_bjt) VALUES(2, ?)",
            (bjt,),
        )
        self.connection.execute(
            "INSERT OR IGNORE INTO schema_versions(version, applied_at_bjt) VALUES(3, ?)", (bjt,))
        self.connection.commit()

    def _recover_interrupted_records(self) -> None:
        """将上次异常退出遗留的烧录记录标记为失败。"""
        epoch_ms, bjt = _now()
        self.connection.execute(
            """UPDATE upgrade_records SET result='INTERRUPTED',
               finished_epoch_ms=?, finished_at_bjt=?,
               duration_seconds=NULL,
               failure_reason=COALESCE(failure_reason, '上位机异常退出或电脑断电')
               WHERE result='RUNNING'""",
            (epoch_ms, bjt),
        )
        self.connection.execute(
            """UPDATE connection_sessions SET disconnected_epoch_ms=?,
               disconnected_at_bjt=?, disconnect_reason='上位机异常退出或电脑断电'
               WHERE disconnected_epoch_ms IS NULL""",
            (epoch_ms, bjt),
        )
        self.connection.commit()

    def add_event(self, session_id: str | None, event_type: str,
                  details: dict[str, object] | None = None) -> None:
        """向本地数据库追加一条操作事件。"""
        epoch_ms, bjt = _now()
        self.connection.execute(
            """INSERT INTO operation_events(
               session_id, occurred_epoch_ms, occurred_at_bjt, event_type, details_json)
               VALUES(?, ?, ?, ?, ?)""",
            (session_id, epoch_ms, bjt, event_type,
             json.dumps(details or {}, ensure_ascii=False)),
        )
        self.connection.commit()
        self.logger.info("%s %s", event_type, details or {})

    def start_session(self, interface_name: str, backend: str, channel: str,
                      bitrate: int, mode: str,
                      device_info: dict[str, object],
                      operator_username: str = "LOCAL") -> str:
        """创建一次 CAN 连接会话记录。"""
        if self.scope and operator_username.casefold() != self.scope.username.casefold():
            raise PermissionError("不能向其他账号的日志库写入记录")
        session_id = str(uuid.uuid4())
        epoch_ms, bjt = _now()
        self.connection.execute(
            """INSERT INTO connection_sessions(
               session_id, connected_epoch_ms, connected_at_bjt,
               interface_name, backend, channel, bitrate, adapter_info,
               stm32_uid, stm32_flash_kb, hardware_major, hardware_minor,
               boot_version_code, app_version_code, mode_at_connect,
               operator_username, device_name)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (session_id, epoch_ms, bjt, interface_name, backend, channel, bitrate,
             str(device_info.get("can_channel_info", "")),
             device_info.get("uid"), device_info.get("flash_kb"),
             device_info.get("hardware_major"), device_info.get("hardware_minor"),
             device_info.get("boot_version_code"), device_info.get("app_version_code"),
             mode, operator_username, audit_device_name(device_info, interface_name)),
        )
        self.connection.commit()
        self.add_event(session_id, "CAN_CONNECTED", {
            "mode": mode, "device_info": device_info,
        })
        return session_id

    def finish_session(self, session_id: str, reason: str) -> None:
        """记录 CAN 会话结束时间和结束原因。"""
        epoch_ms, bjt = _now()
        self.add_event(session_id, "CAN_DISCONNECTED", {"reason": reason})
        self.connection.execute(
            """UPDATE connection_sessions SET disconnected_epoch_ms=?,
               disconnected_at_bjt=?, disconnect_reason=? WHERE session_id=?""",
            (epoch_ms, bjt, reason, session_id),
        )
        self.connection.commit()

        from .connection_trace import archive_connection
        archive_connection(self, session_id)

    def start_upgrade(self, session_id: str,
                      metadata: dict[str, object],
                      operator_username: str = "LOCAL") -> str:
        """创建固件烧录记录并保存固件元数据。"""
        if self.scope and operator_username.casefold() != self.scope.username.casefold():
            raise PermissionError("任务账号与当前登录账号不一致")
        upgrade_id = str(uuid.uuid4())
        epoch_ms, bjt = _now()
        self.connection.execute(
            """INSERT INTO upgrade_records(
               upgrade_id, session_id, started_epoch_ms, started_at_bjt, result,
               firmware_path, firmware_file_name, firmware_file_format,
               firmware_file_size, firmware_sha256, firmware_crc32,
               firmware_app_version_code, key_id, operator_username)
               VALUES(?, ?, ?, ?, 'RUNNING', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (upgrade_id, session_id, epoch_ms, bjt,
             metadata.get("firmware_path"), metadata.get("firmware_file_name"),
             metadata.get("firmware_file_format"), metadata.get("firmware_file_size"),
             metadata.get("firmware_sha256"), metadata.get("firmware_crc32"),
             metadata.get("firmware_app_version_code"), metadata.get("key_id"),
             operator_username),
        )
        record_computer(self.connection, upgrade_id)
        self.connection.commit()
        self.add_event(session_id, "FLASH_STARTED", {
            "upgrade_id": upgrade_id,
            "file_name": metadata.get("firmware_file_name"),
        })
        return upgrade_id

    def finish_upgrade(self, upgrade_id: str, success: bool,
                       error_message: str = "",
                       elapsed_seconds: float | None = None) -> None:
        """结束烧录并保存成功耗时；失败以结果字段表示，耗时保存NULL。"""
        epoch_ms, bjt = _now()
        command_match = COMMAND_PATTERN.search(error_message)
        status_match = STATUS_PATTERN.search(error_message)
        command = int(command_match.group(1), 16) if command_match else None
        status = int(status_match.group(1), 16) if status_match else None
        result = "SUCCESS" if success else "FAILED"
        row = self.connection.execute(
            """SELECT session_id, started_epoch_ms FROM upgrade_records
               WHERE upgrade_id=?""",
            (upgrade_id,),
        ).fetchone()
        duration_seconds = None
        if success:
            duration_seconds = (
                max(0.0, float(elapsed_seconds))
                if elapsed_seconds is not None
                else max(0.0, (epoch_ms - int(row[1])) / 1000.0) if row else 0.0
            )
            duration_seconds = round(duration_seconds, 3)
        self.connection.execute(
            """UPDATE upgrade_records SET finished_epoch_ms=?, finished_at_bjt=?,
               result=?, failed_command_code=?, failed_status_code=?, failure_reason=?,
               duration_seconds=?
               WHERE upgrade_id=?""",
            (epoch_ms, bjt, result, command, status,
             None if success else error_message, duration_seconds, upgrade_id),
        )
        self.connection.commit()
        if row:
            self.add_event(row[0], "FLASH_SUCCEEDED" if success else "FLASH_FAILED", {
                "upgrade_id": upgrade_id, "command_code": command,
                "status_code": status, "reason": error_message,
                "duration_seconds": duration_seconds,
            })

    def cloud_flash_snapshot(
        self, upgrade_id: str, machine_public_id: str
    ) -> dict[str, object] | None:
        """生成云端上传所需的不可变快照，不包含固件内容和密钥原文。"""
        row = self.connection.execute(
            """SELECT u.upgrade_id, u.started_at_bjt, u.finished_at_bjt, u.result,
                      u.firmware_file_name, u.firmware_file_format,
                      u.firmware_file_size, u.firmware_sha256,
                      u.firmware_app_version_code, u.key_id,
                      u.failed_command_code, u.failure_reason, u.duration_seconds,
                      COALESCE(d.interface_name,s.interface_name), COALESCE(d.channel,s.channel),
                      COALESCE(d.bitrate,s.bitrate), COALESCE(d.stm32_uid,s.stm32_uid),
                      COALESCE(d.stm32_flash_kb,s.stm32_flash_kb),
                      COALESCE(d.hardware_major,s.hardware_major), COALESCE(d.hardware_minor,s.hardware_minor),
                      s.boot_version_code, COALESCE(d.app_version_code,s.app_version_code),
                      COALESCE(d.mode_before,s.mode_at_connect)
               FROM upgrade_records AS u
               JOIN connection_sessions AS s ON s.session_id=u.session_id
               LEFT JOIN upgrade_device_snapshots AS d ON d.upgrade_id=u.upgrade_id
               WHERE u.upgrade_id=? AND u.result<>'RUNNING'
                 AND COALESCE(d.backend,s.backend) NOT IN ('virtual', 'simulated')""",
            (upgrade_id,),
        ).fetchone()
        if not row:
            return None

        def version_text(value: object) -> str | None:
            """将历史数值字段统一转为 App 型号_主版本_次版本格式。"""
            if value is None:
                return None
            number = int(value)
            return format_version_code(number)

        source_match = re.search(r"App\s*([AB])", str(row[22] or ""), re.IGNORECASE)
        source_slot = source_match.group(1).upper() if source_match else None
        target_slot = {"A": "B", "B": "A"}.get(source_slot)
        status = {"SUCCESS": "SUCCEEDED", "FAILED": "FAILED",
                  "INTERRUPTED": "INTERRUPTED"}.get(str(row[3]), "FAILED")
        uid = re.sub(r"[^0-9A-Fa-f]", "", str(row[16] or "")).upper()
        firmware_size = int(row[6] or 0)
        firmware_sha256 = str(row[7] or "").lower()
        bitrate = int(row[15] or 0)
        firmware_format = str(row[5] or "BIN").upper()
        if (
            len(uid) != 24 or firmware_size <= 0 or len(firmware_sha256) != 64
            or bitrate <= 0 or firmware_format not in {"BIN", "HEX", "IHX"}
        ):
            # 旧数据可能缺少UID或固件摘要；继续保留本地，不伪造字段上传。
            return None
        return {
            "event_id": str(row[0]),
            "machine_public_id": machine_public_id,
            "device_uid": uid,
            "can_adapter": str(row[13] or "UNKNOWN"),
            "can_channel": str(row[14] or "UNKNOWN"),
            "can_bitrate": bitrate,
            "hardware_info": {
                "flash_kb": row[17], "hardware_major": row[18],
                "hardware_minor": row[19],
                "upgrade_strategy": "PRIMARY_SECONDARY_SWAP",
                "runtime_partition": "PRIMARY",
            },
            "source_slot": source_slot,
            "target_slot": target_slot,
            "app_version_before": version_text(row[21]),
            "app_version_after": version_text(row[8]),
            "firmware_file_name": str(row[4] or "UNKNOWN.BIN"),
            "firmware_file_format": firmware_format,
            "firmware_file_size": firmware_size,
            "firmware_sha256": firmware_sha256,
            "key_id": str(row[9]) if row[9] else None,
            "status": status,
            "duration_seconds": float(row[12]) if status == "SUCCEEDED" and row[12] is not None else None,
            "operator_public_id": getattr(self.scope, "account_id", None),
            "error_command": (
                f"0x{int(row[10]):02X}" if row[10] is not None else None
            ),
            "error_message": str(row[11]) if row[11] else None,
            # 本地数据库为方便查看保存北京时间；上传协议必须转换成UTC，
            # 避免MySQL丢失时区后网页再次增加8小时。
            "started_at": _cloud_utc_iso(str(row[1])),
            "completed_at": _cloud_utc_iso(str(row[2])) if row[2] else None,
        }

    def cloud_flash_snapshots(
        self, machine_public_id: str, limit: int = 200
    ) -> list[dict[str, object]]:
        """返回全部已结束记录；Outbox的event_id去重使启动恢复可重复执行。"""
        rows = self.connection.execute(
            "SELECT upgrade_id FROM upgrade_records WHERE result<>'RUNNING' AND cloud_synced=0 LIMIT ?",
            (max(1, min(int(limit), 200)),)
        ).fetchall()
        snapshots = [
            self.cloud_flash_snapshot(str(row[0]), machine_public_id) for row in rows
        ]
        return [snapshot for snapshot in snapshots if snapshot is not None]

    def query_usage_logs(self, start_epoch_ms=None, end_epoch_ms=None, hardware_id='', page=1, page_size=20):
        """保持GUI接口不变；新库加密，旧库仅按原账号只读合并，不补写设备信息。"""
        username = self.scope.username if self.scope else None
        return combined_history(self, username, start_epoch_ms=start_epoch_ms,
                                end_epoch_ms=end_epoch_ms, hardware_id=hardware_id,
                                page=page, page_size=page_size)

    def _query_current_usage_logs(
        self,
        start_epoch_ms: int | None = None,
        end_epoch_ms: int | None = None,
        hardware_id: str = "",
        page: int = 1,
        page_size: int = 20,
        operator_username: str | None = None,
    ) -> dict[str, object]:
        """按时间及本次UID查询；新任务用独立快照，旧记录原样读取、不回填。"""
        page_size = max(1, min(int(page_size), 200))
        page = max(1, int(page))
        conditions = ["u.result<>'RUNNING'"]
        parameters: list[object] = []
        if operator_username:
            conditions.append("u.operator_username=? COLLATE NOCASE")
            parameters.append(operator_username)
        # 搜索时间以烧录结束时刻为主，旧记录没有结束时刻时回退到开始时刻。
        time_column = "COALESCE(u.finished_epoch_ms, u.started_epoch_ms)"
        if start_epoch_ms is not None:
            conditions.append(f"{time_column}>=?")
            parameters.append(int(start_epoch_ms))
        if end_epoch_ms is not None:
            conditions.append(f"{time_column}<=?")
            parameters.append(int(end_epoch_ms))
        if hardware_id.strip():
            conditions.append("LOWER(COALESCE(d.stm32_uid, s.stm32_uid, '')) LIKE ?")
            parameters.append(f"%{hardware_id.strip().lower()}%")
        where_clause = " AND ".join(conditions)
        total = int(self.connection.execute(
            f"""SELECT COUNT(*)
                FROM upgrade_records AS u
                JOIN connection_sessions AS s ON s.session_id=u.session_id
                LEFT JOIN upgrade_device_snapshots AS d ON d.upgrade_id=u.upgrade_id
                WHERE {where_clause}""",
            parameters,
        ).fetchone()[0])
        total_pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, total_pages)
        offset = (page - 1) * page_size
        rows = self.connection.execute(
            f"""SELECT u.finished_at_bjt, COALESCE(d.stm32_uid,s.stm32_uid),
                       COALESCE(d.interface_name,s.interface_name), COALESCE(d.channel,s.channel),
                       u.firmware_file_name, u.result, u.duration_seconds,
                       COALESCE(d.device_name,s.device_name), COALESCE(d.stm32_flash_kb,s.stm32_flash_kb),
                       u.upgrade_id
                FROM upgrade_records AS u
                JOIN connection_sessions AS s ON s.session_id=u.session_id
                LEFT JOIN upgrade_device_snapshots AS d ON d.upgrade_id=u.upgrade_id
                WHERE {where_clause}
                ORDER BY u.started_epoch_ms DESC LIMIT ? OFFSET ?""",
            [*parameters, page_size, offset],
        ).fetchall()
        result_names = {
            "SUCCESS": "成功", "FAILED": "失败", "INTERRUPTED": "中断",
        }
        values = [
            {
                "time": _display_bjt(row[0]),
                "upgrade_id": row[9],
                "hardware_id": row[1] or "未知",
                "device_name": historical_device_name(row[7], row[8], row[2] or ""),
                # 界面只展示适配器名称；通道仍完整保存在会话中供故障排查。
                "adapter": row[2] or "",
                "firmware": row[4] or "",
                "result": result_names.get(row[5], row[5] or ""),
                "duration_seconds": (
                    ("失败" if row[5] == "FAILED" else "中断" if row[5] == "INTERRUPTED" else "--")
                    if row[6] is None or float(row[6]) < 0
                    else f"{float(row[6]):.3f}"
                ),
            }
            for row in rows
        ]
        return {
            "rows": values,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        }

    def recent_usage_logs(self, limit: int = 200) -> list[dict[str, object]]:
        """兼容旧调用：返回最近若干条精简历史记录。"""
        result = self.query_usage_logs(page=1, page_size=max(1, min(int(limit), 200)))
        return list(result["rows"])

    def close(self) -> None:
        """释放当前对象持有的连接和运行资源。"""
        self.connection.close()
        if getattr(self, "_writer_lock", None) is not None:
            self._writer_lock.close()
