"""离屏Qt验证全部字段、报文分页和后台导出，不操作用户桌面或CAN。"""
import os
import unittest
from unittest.mock import patch
from fixtures import AuditFixture
from PyQt6.QtWidgets import QApplication
from viewer.window import ViewerWindow
from viewer.detail_dialog import DetailDialog
from viewer.frames_dialog import FramesDialog
from viewer.formatting import display_value
from viewer.application import icon_path
from app.gui.popovers import PopoverMessageBox as QMessageBox

class InterfaceTests(AuditFixture, unittest.TestCase):
    """所有UI数据均来自本测试临时加密库，不读取默认用户目录。"""

    @classmethod
    def setUpClass(cls):
        """测试统一复用一个Qt应用，避免测试间销毁底层事件循环。"""
        cls.app = QApplication.instance() or QApplication([])

    def test_main_window_details_and_frames(self):
        """扫描、解锁、表选择、关联详情和第3页50帧形成完整可用流程。"""
        with patch("viewer.window.discover_databases", return_value=[self.store.path]):
            window = ViewerWindow()
        try:
            self.assertTrue(window.open_path(self.store.path))
            self.assertIn("只读", window.info.text())
            self.assertEqual(window.panel.table.rowCount(), 1)
            row = window.panel.items[0]
            detail = DetailDialog(window.reader, "upgrade_records", row, window)
            try:
                self.assertIn("设备UID", detail.summary.toPlainText())
                self.assertIn("4096", detail.summary.toPlainText())
                self.assertTrue(detail.frames.isEnabled())
                self.assertEqual(detail.export.text(), "导出CAN报文（ASC）")
                frames = FramesDialog(window.reader, self.task_id, detail)
                try:
                    frames.load(3)
                    self.assertEqual(frames.table.rowCount(), 50)
                    self.assertIn("450", frames.status.text())
                finally:
                    frames.close()
            finally:
                detail.close()
            window.tables.setCurrentIndex(window.tables.findData("operation_events"))
            self.assertGreater(window.panel.table.columnCount(), 3)
        finally:
            window.close()
            self.app.processEvents()

    def test_missing_trace_shows_summary_without_fake_frames(self):
        """旧记录保留基础信息，只有实际存在且未清理的轨迹才能启用CAN按钮。"""
        self.store.connection.execute("UPDATE trace_tasks SET details_purged=1 WHERE task_id=?", (self.task_id,))
        self.store.connection.commit()
        reader = self.reader()
        row = reader.rows("upgrade_records")["rows"][0]
        detail = DetailDialog(reader, "upgrade_records", row)
        try:
            self.assertFalse(detail.frames.isEnabled())
            self.assertIn("清理", detail.status.text())
            self.assertIn("sample_100%.hex", detail.summary.toPlainText())
        finally:
            detail.close()

    def test_asc_export_path_and_cancel(self):
        """管理员另存入口仅选择ASC，取消不会启动后台任务或生成文件。"""
        reader = self.reader()
        detail = DetailDialog(reader, "upgrade_records", reader.rows("upgrade_records")["rows"][0])
        try:
            with patch("viewer.detail_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.No), \
                    patch("viewer.detail_dialog.QFileDialog.getSaveFileName") as choose:
                detail.export_trace()
                choose.assert_not_called()
            with patch("viewer.detail_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
                    patch("viewer.detail_dialog.QFileDialog.getSaveFileName", return_value=("", "")) as choose:
                detail.export_trace()
                self.assertTrue(choose.call_args.args[2].endswith(".asc"))
                self.assertEqual(choose.call_args.args[3], "CAN报文 (*.asc)")
            self.assertIsNone(detail.job)
        finally:
            detail.close()

    def test_time_failure_and_icon(self):
        """时间按北京时间且无ISO标记，失败不是-1，高清图标来自既有icons。"""
        self.assertEqual(display_value("started_at", 0), "1970-01-01 08:00:00")
        self.assertEqual(display_value("duration_seconds", -1, {"result":"FAILED"}), "失败")
        self.assertEqual(display_value("actual_seconds", None, {"result":"INTERRUPTED"}), "--")
        self.assertTrue(icon_path().is_file())

    def test_viewer_does_not_load_can_controls(self):
        """独立查看器不能间接加载上位机或打开CAN，缩小依赖和误操作面。"""
        import sys
        self.assertNotIn("app.gui.main_window", sys.modules)
        self.assertNotIn("app.canbus.hardware", sys.modules)

    def test_startup_check_does_not_load_admin_key_or_scan_accounts(self):
        """发行自检不触碰真实密钥路径或日志目录，正常启动默认行为不变。"""
        with patch("viewer.key_controls.load_recovery_key", side_effect=AssertionError("不得读私钥")), \
                patch("viewer.window.discover_databases", side_effect=AssertionError("不得扫描")):
            window = ViewerWindow(startup_check=True)
        try:
            self.assertIsNone(window.admin_key)
            self.assertEqual(window.accounts.count(), 0)
            self.assertFalse(window.isVisible())
        finally:
            window.close()
            self.app.processEvents()

if __name__ == "__main__":
    unittest.main()
