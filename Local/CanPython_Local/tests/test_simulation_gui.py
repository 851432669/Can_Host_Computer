"""用真实 Qt 后台线程串联模拟连接、烧录与回滚界面。"""
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from app.gui.popovers import PopoverMessageBox as QMessageBox
from PyQt6.QtTest import QTest

from app.gui.main_window import MainWindow
from app.domain.protocol import APP_VERSION_DESCRIPTOR_MAGIC, APP_VERSION_DESCRIPTOR_TRAILER
from tests.hex_fixture import write_hex


class SimulationGuiTests(unittest.TestCase):
    def test_complete_simulated_gui_flow(self):
        """从正常硬件列表选择 Virtual CAN，验证烧录、回滚、进度和版本的联动。"""
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "CAN_SIMULATION_FAST": "1",
            "CAN_UPGRADE_DATA_DIR": directory,
        }):
            session = SimpleNamespace(
                username="SIMULATION", display_name="测试", machine_id="SIM",
                role="ADMIN", authorization_end_utc="2099-01-01T00:00:00Z",
                login_mode="SIMULATION", access_token=None, unread_ticket_count=0,
            )
            window = MainWindow(session)
            # GUI/CAN 用例显式注入假授权服务；正式入口注入真实认证服务。
            window._auth_service = SimpleNamespace(authorize_operation=lambda user, op: None)
            window._countdown_timer.stop()
            firmware = Path(directory) / "test.hex"
            image = bytearray(b"\xff" * 4096)
            struct.pack_into("<II", image, 0, 0x20005000, 0x08008101)
            struct.pack_into("<IIII", image, 32, APP_VERSION_DESCRIPTOR_MAGIC,
                             1000002, ~1000002 & 0xffffffff, APP_VERSION_DESCRIPTOR_TRAILER)
            write_hex(firmware, image)

            def settle():
                """让 Qt 正常交付工作线程的进度、成功与释放信号，限制最长等待。"""
                deadline = time.monotonic() + 20
                while window._operation_running and time.monotonic() < deadline:
                    QTest.qWait(20)
                app.processEvents()
                QTest.qWait(100)
                window._poll_timer.stop()
                self.assertFalse(window._operation_running, "模拟工作线程没有结束")

            try:
                self.assertGreater(window.interface.count(), 1)
                self.assertGreaterEqual(window.interface.findText("PEAK PCAN"), 0)
                window.interface.setCurrentText("Virtual CAN")
                self.assertEqual(window.channel.currentText(), "CAN1")
                window.connect_can()
                settle()
                self.assertTrue(window._connected)
                window.firmware.setText(str(firmware))
                window.start_operation("flash")
                settle()
                self.assertEqual(window.progress_bar.value(), 100)
                self.assertIn("烧录完成", window.log.toPlainText())
                identity = window._audit_store.connection.execute(
                    "SELECT stm32_uid,app_version_code FROM upgrade_device_snapshots").fetchall()
                self.assertEqual(len(identity), 1)
                self.assertEqual(len(identity[0][0]), 24)
                self.assertGreater(identity[0][1], 0)
                window.probe_status()
                settle()
                self.assertIn("版本 1_0_2", window.flash_page.mode_status.text())
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                    window.start_operation("rollback")
                settle()
                self.assertEqual(window.progress_bar.value(), 100)
                window.probe_status()
                settle()
                self.assertIn("版本 1_0_0", window.flash_page.mode_status.text())
                self.assertNotIn("错误：", window.log.toPlainText())
                if hasattr(window, "_cloud_outbox"):
                    count = window._cloud_outbox.db.execute("SELECT COUNT(*) FROM cloud_outbox").fetchone()[0]
                    self.assertEqual(count, 0, "模拟记录不能进入服务器补传队列")
            finally:
                window._poll_timer.stop()
                window.close()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
