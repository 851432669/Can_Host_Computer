"""设备名称日志、旧库迁移及适配器简洁显示回归。"""
import inspect
from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from app.storage.audit import LocalAuditStore
from app.gui.widgets.usage_history import UsageHistoryWidget


class DeviceHistoryTests(unittest.TestCase):
    """两版共用同一组数据接口检查，不连接CAN或服务器。"""

    @classmethod
    def setUpClass(cls):
        """历史表格控件使用唯一离屏Qt应用。"""
        cls.app = QApplication.instance() or QApplication([])

    def _query(self, store):
        """适配Local账号隔离参数，Cloud仍保留它原有的查询接口。"""
        kwargs = {"operator_username": "tester"} if "operator_username" in inspect.signature(
            store.query_usage_logs).parameters else {}
        return store.query_usage_logs(**kwargs)

    def test_new_records_persist_device_name_and_hide_channel_only_in_ui(self):
        """设备名在UID之前展示；通道不展示但仍完整保留在数据库。"""
        with tempfile.TemporaryDirectory() as folder:
            store = LocalAuditStore(Path(folder) / "audit.db")
            session = store.start_session("PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000,
                                          "App 模式", {"uid": "TEST-UID", "flash_kb": 128}, "tester")
            upgrade = store.start_upgrade(session, {"firmware_file_name": "app.hex"}, "tester")
            store.finish_upgrade(upgrade, True, elapsed_seconds=2.345)
            data = self._query(store)
            row = data["rows"][0]
            self.assertEqual(row["device_name"], "STM32F103CBT6")
            self.assertEqual(row["adapter"], "PEAK PCAN")
            stored = store.connection.execute(
                "SELECT device_name,channel FROM connection_sessions WHERE session_id=?",
                (session,)).fetchone()
            self.assertEqual(tuple(stored), ("STM32F103CBT6", "PCAN_USBBUS1"))
            widget = UsageHistoryWidget(lambda *_: data)
            widget.set_history(data["rows"])
            self.assertEqual(widget.history.columnCount(), 7)
            self.assertEqual(widget.history.horizontalHeaderItem(1).text(), "设备名")
            self.assertEqual(widget.history.horizontalHeaderItem(2).text(), "设备UID")
            self.assertEqual(widget.history.item(0, 1).text(), "STM32F103CBT6")
            self.assertEqual(widget.history.item(0, 2).text(), "TEST-UID")
            self.assertEqual(widget.history.item(0, 3).text(), "PEAK PCAN")
            widget.close()
            store.close()

    def test_old_database_is_migrated_without_losing_history(self):
        """模拟增加设备名前的数据库；自动补列，旧记录可显示，新记录仍能追加。"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            store = LocalAuditStore(path)
            session = store.start_session("PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000,
                                          "App 模式", {"uid": "OLD-UID", "flash_kb": 128}, "tester")
            upgrade = store.start_upgrade(session, {"firmware_file_name": "old.hex"}, "tester")
            store.finish_upgrade(upgrade, True, elapsed_seconds=1)
            store.close()
            with closing(sqlite3.connect(path)) as database:
                database.execute("ALTER TABLE connection_sessions DROP COLUMN device_name")
                database.commit()
            restored = LocalAuditStore(path)
            self.assertIn("device_name", {
                row[1] for row in restored.connection.execute("PRAGMA table_info(connection_sessions)")})
            data = self._query(restored)
            self.assertEqual(data["total"], 1)
            self.assertEqual(data["rows"][0]["device_name"], "STM32F103CBT6")
            self.assertEqual(data["rows"][0]["firmware"], "old.hex")
            restored.close()


if __name__ == "__main__":
    unittest.main()

