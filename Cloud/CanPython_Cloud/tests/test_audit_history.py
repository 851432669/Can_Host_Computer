"""本地使用日志和烧录耗时接口回归测试。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.storage.audit import LocalAuditStore


class AuditHistoryTest(unittest.TestCase):
    def test_success_duration_and_failure_minus_one(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = LocalAuditStore(Path(directory) / "history.db")
            session = store.start_session(
                "PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000,
                "App 模式，当前运行 App A",
                {"uid": "001122", "flash_kb": 128}, "tester",
            )
            success = store.start_upgrade(session, {
                "firmware_file_name": "CAN_App_B.bin",
            }, "tester")
            store.finish_upgrade(success, True, elapsed_seconds=12.3456)
            failed = store.start_upgrade(session, {
                "firmware_file_name": "CAN_App_A.hex",
            }, "tester")
            store.finish_upgrade(failed, False, "命令 0x12 失败")
            rows = store.recent_usage_logs()
            self.assertEqual(rows[0]["duration_seconds"], "-1")
            self.assertEqual(rows[1]["duration_seconds"], "12.346")
            self.assertEqual(rows[1]["hardware_id"], "001122")
            self.assertNotIn("T", rows[1]["time"])
            self.assertNotIn("+08:00", rows[1]["time"])

            page = store.query_usage_logs(hardware_id="112", page=1, page_size=1)
            self.assertEqual(page["total"], 2)
            self.assertEqual(page["total_pages"], 2)
            self.assertEqual(len(page["rows"]), 1)
            second_page = store.query_usage_logs(
                hardware_id="001122", page=2, page_size=1
            )
            self.assertEqual(second_page["page"], 2)
            self.assertEqual(len(second_page["rows"]), 1)
            store.close()


if __name__ == "__main__":
    unittest.main()
