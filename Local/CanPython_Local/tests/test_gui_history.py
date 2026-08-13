"""三页GUI、弹出式时间筛选、分页和烧录耗时日志回归测试。"""

from __future__ import annotations

import os
import tempfile
import time
import unittest


# 必须在导入Qt前指定离屏平台，测试不会弹出真实窗口。
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.gui.main_window import MainWindow  # noqa: E402
from app.gui.widgets import UsageHistoryWidget  # noqa: E402
from app.auth import AuthSession  # noqa: E402


class GuiHistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_compact_filter_and_twenty_item_paging(self) -> None:
        calls: list[tuple[object, ...]] = []

        def query(start, end, hardware_id, page, page_size):
            calls.append((start, end, hardware_id, page, page_size))
            return {
                "rows": [{"time": "2026-08-10 12:00:00"}] * page_size,
                "page": page,
                "page_size": page_size,
                "total": 29,
                "total_pages": 2,
            }

        widget = UsageHistoryWidget(query)
        widget.refresh(reset_page=True)
        self.assertEqual(calls[-1][4], 20)
        self.assertEqual(widget.history.rowCount(), 20)
        self.assertEqual(widget.page_label.text(), "第 1 / 2 页")
        self.assertIn("~", widget.date_range.button.text())
        widget._next_page()
        self.assertEqual(calls[-1][3], 2)
        widget.close()

    def test_main_window_pages_and_flash_duration_log(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            old_data_dir = os.environ.get("CAN_UPGRADE_DATA_DIR")
            os.environ["CAN_UPGRADE_DATA_DIR"] = directory
            try:
                window = MainWindow()
                self.assertEqual(window.page_stack.count(), 3)
                self.assertTrue(window.rollback_button.isHidden())
                window._operation_name = "flash"
                window._active_upgrade_started_at = time.monotonic() - 1.25
                window.operation_finished({"message": "烧录完成，已跳转App"})
                self.assertIn("烧录耗时：", window.log.toPlainText())
                window.close()

                admin = MainWindow(AuthSession(
                    "admin", "管理员", "PC-TEST", "ADMIN", "2099-01-01T00:00:00Z"
                ))
                self.assertFalse(admin.rollback_button.isHidden())
                admin.close()
            finally:
                if old_data_dir is None:
                    os.environ.pop("CAN_UPGRADE_DATA_DIR", None)
                else:
                    os.environ["CAN_UPGRADE_DATA_DIR"] = old_data_dir

    def test_main_window_scopes_history_to_current_admin_account(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            old_data_dir = os.environ.get("CAN_UPGRADE_DATA_DIR")
            os.environ["CAN_UPGRADE_DATA_DIR"] = directory
            window = None
            try:
                window = MainWindow(AuthSession(
                    "AdminOne", "Administrator", "PC-TEST", "ADMIN",
                    "2099-01-01T00:00:00Z",
                ))
                real_store = window._audit_store
                calls: list[tuple[object, ...]] = []

                class RecordingStore:
                    def query_usage_logs(self, *args):
                        calls.append(args)
                        return {
                            "rows": [], "page": 1, "page_size": 20,
                            "total": 0, "total_pages": 1,
                        }

                window._audit_store = RecordingStore()
                window._query_usage_history(100, 200, "STM32", 2, 20)
                self.assertEqual(
                    calls,
                    [("AdminOne", 100, 200, "STM32", 2, 20)],
                )
                window._audit_store = real_store
            finally:
                if window is not None:
                    window.close()
                if old_data_dir is None:
                    os.environ.pop("CAN_UPGRADE_DATA_DIR", None)
                else:
                    os.environ["CAN_UPGRADE_DATA_DIR"] = old_data_dir


if __name__ == "__main__":
    unittest.main()
