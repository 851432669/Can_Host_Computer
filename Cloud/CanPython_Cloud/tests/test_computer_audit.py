"""共享账号的来源电脑逐次记录，旧记录不补造；不连接真实CAN。"""
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from app.storage.audit import LocalAuditStore
from app.storage.flash_snapshot import FlashAuditRequest, append_flash_record
from app.storage.trace_recorder import TraceRecorder


class ComputerAuditTests(unittest.TestCase):
    def test_same_account_preserves_different_execution_computers(self):
        """两次执行的电脑ID分别落盘，详情上下文和诊断导出使用原始值。"""
        with tempfile.TemporaryDirectory() as folder:
            store = LocalAuditStore(Path(folder) / "data/audit.db")
            try:
                info = dict(uid="00112233445566778899AABB", flash_kb=128,
                    hardware_major=1, hardware_minor=0, app_version_code=1000000, protocol_version=1)
                session = store.start_session("test", "virtual", "0", 125000, "App 模式", info, "shared")
                request = FlashAuditRequest(store.path, session, "shared", "test", "virtual", "0", 125000,
                    computer_id="PC-ONE")
                first = append_flash_record(request, "App 模式", info, {})
                second_request = replace(request, computer_id="PC-TWO")
                second = append_flash_record(second_request, "App 模式", info, {})
                rows = dict(store.connection.execute("SELECT upgrade_id,computer_id FROM upgrade_computers"))
                self.assertEqual(rows, {first: "PC-ONE", second: "PC-TWO"})
                trace = TraceRecorder(second_request, second, "flash", {"computer_id": "PC-SPOOFED"})
                self.assertEqual(trace.close(True), "")
                context = json.loads(store.connection.execute(
                    "SELECT context_json FROM trace_tasks WHERE task_id=?", (second,)).fetchone()[0])
                self.assertEqual(context["computer_id"], "PC-TWO")
                with self.assertRaises(sqlite3.IntegrityError):
                    store.connection.execute("UPDATE upgrade_computers SET computer_id='PC-OTHER'")
                store.connection.rollback()
            finally:
                store.close()

    def test_schema_upgrade_does_not_backfill_old_computer_ids(self):
        """新增来源表不会把运行升级程序的电脑写进历史记录。"""
        from app.storage.computer_audit import ensure_computer_schema
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE upgrade_records(upgrade_id TEXT PRIMARY KEY)")
            db.execute("INSERT INTO upgrade_records VALUES('historical-task')")
            ensure_computer_schema(db)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM upgrade_computers").fetchone()[0], 0)
