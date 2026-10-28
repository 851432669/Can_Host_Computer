"""按次创建烧录记录和不可变设备快照；后台线程使用独立SQLite连接，不改历史会话。"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import time
import uuid
from ..domain.flash_identity import validate_flash_identity
from .device_names import audit_device_name
from .secure_db import connect_database
from .computer_audit import ensure_computer_schema, record_computer
from ..security.computer_identity import computer_public_id
from dataclasses import field


@dataclass(frozen=True)
class FlashAuditRequest:
    """GUI提交的本次固定上下文；设备字段必须由工作线程另行实时查询。"""
    database_path: Path
    session_id: str
    operator_username: str
    interface_name: str
    backend: str
    channel: str
    bitrate: int
    database_key: bytes | None = field(default=None, repr=False)
    owner_id: str = ""
    computer_id: str = field(default_factory=computer_public_id)


def ensure_flash_snapshot_schema(connection) -> None:
    """LocalAuditStore建表时调用；只增加新表和保护触发器，绝不回填或改写旧记录。"""
    ensure_computer_schema(connection)
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS upgrade_device_snapshots (
            upgrade_id TEXT PRIMARY KEY REFERENCES upgrade_records(upgrade_id),
            stm32_uid TEXT NOT NULL CHECK(length(stm32_uid)=24),
            device_name TEXT NOT NULL, stm32_flash_kb INTEGER NOT NULL,
            hardware_major INTEGER NOT NULL, hardware_minor INTEGER NOT NULL,
            app_version_code INTEGER NOT NULL, protocol_version INTEGER NOT NULL,
            mode_before TEXT NOT NULL, interface_name TEXT NOT NULL,
            backend TEXT NOT NULL, channel TEXT NOT NULL, bitrate INTEGER NOT NULL,
            adapter_info TEXT NOT NULL, captured_at_bjt TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS immutable_upgrade_device_snapshot
        BEFORE UPDATE ON upgrade_device_snapshots
        BEGIN
            SELECT RAISE(ABORT, 'upgrade device snapshots are immutable');
        END;
    """)


def append_flash_record(request: FlashAuditRequest, mode: str, info: dict, metadata: dict, record_id=None) -> str:
    """工作线程在首次升级命令前调用；记录与快照同一事务提交，失败就不允许开始烧录。"""
    snapshot = validate_flash_identity(info)
    if not mode.startswith(("Boot 模式", "App 模式")):
        raise ValueError("当前STM32模式未确认")
    path = Path(request.database_path)
    if str(path) == ":memory:":
        raise ValueError("当前记录库不能持久保存")
    record_id = record_id or str(uuid.uuid4())
    epoch_ms = int(time.time() * 1000)
    bjt = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="milliseconds")
    # mode=rw拒绝悄悄创建空库；不使用LocalAuditStore，避免后台线程触发旧任务恢复。
    if not path.is_file():
        raise ValueError("本次审计库不存在")
    with closing(connect_database(path, request.database_key)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            parent = connection.execute(
                "SELECT interface_name,backend,channel,bitrate,operator_username FROM connection_sessions WHERE session_id=?",
                (request.session_id,)).fetchone()
            expected = (request.interface_name, request.backend, request.channel, request.bitrate)
            if parent is None or tuple(parent[:4]) != expected or str(parent[4]).casefold() != request.operator_username.casefold():
                raise ValueError("本次CAN连接记录无效，请断开并重新连接")
            connection.execute("""
                INSERT INTO upgrade_records(
                    upgrade_id,session_id,started_epoch_ms,started_at_bjt,result,
                    firmware_path,firmware_file_name,firmware_file_format,firmware_file_size,
                    firmware_sha256,firmware_crc32,firmware_app_version_code,key_id,operator_username)
                VALUES(?,?,?,?,'RUNNING',?,?,?,?,?,?,?,?,?)
            """, (record_id, request.session_id, epoch_ms, bjt,
                  metadata.get("firmware_path"), metadata.get("firmware_file_name"),
                  metadata.get("firmware_file_format"), metadata.get("firmware_file_size"),
                  metadata.get("firmware_sha256"), metadata.get("firmware_crc32"),
                  metadata.get("firmware_app_version_code"), metadata.get("key_id"),
                  request.operator_username))
            record_computer(connection, record_id, request.computer_id)
            connection.execute("""
                INSERT INTO upgrade_device_snapshots(
                    upgrade_id,stm32_uid,device_name,stm32_flash_kb,hardware_major,
                    hardware_minor,app_version_code,protocol_version,mode_before,
                    interface_name,backend,channel,bitrate,adapter_info,captured_at_bjt)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (record_id, snapshot["uid"], audit_device_name(snapshot, request.interface_name),
                  snapshot["flash_kb"], snapshot["hardware_major"], snapshot["hardware_minor"],
                  snapshot["app_version_code"], snapshot["protocol_version"], mode,
                  request.interface_name, request.backend, request.channel, request.bitrate,
                  snapshot.get("can_channel_info", ""), bjt))
            connection.execute("""
                INSERT INTO operation_events(
                    session_id,occurred_epoch_ms,occurred_at_bjt,event_type,details_json)
                VALUES(?,?,?,'FLASH_STARTED',?)
            """, (request.session_id, epoch_ms, bjt, json.dumps({
                "upgrade_id": record_id, "uid": snapshot["uid"],
                "file_name": metadata.get("firmware_file_name"),
            }, ensure_ascii=False)))
    return record_id

