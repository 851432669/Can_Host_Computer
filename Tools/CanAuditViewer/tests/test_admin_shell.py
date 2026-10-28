"""合并管理员工具的惰性签发页和审计电脑来源展示。"""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QPushButton
from fixtures import AuditFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Local/LocalAuthAdmin"))
from admin_tool.shell import AdminManagerWindow
from viewer.formatting import readable_summary


class AdminShellTests(AuditFixture, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """离屏复用Qt应用，所有库由AuditFixture在临时目录中创建。"""
        cls.app = QApplication.instance() or QApplication([])

    def test_startup_check_has_two_tabs_and_does_not_open_signing_database(self):
        """自检无需私钥/账号库，正常选择签发页后才初始化签发组件。"""
        with patch("issuance_store.IssuanceStore", side_effect=AssertionError("不得创建数据库")):
            window = AdminManagerWindow(startup_check=True)
        try:
            self.assertEqual(window.tabs.count(), 2)
            self.assertIsNone(window.signer)
            self.assertIn("日志", window.tabs.tabText(0))
        finally:
            window.close()

    def test_viewer_displays_actual_execution_computer(self):
        """只读详情关联烧录时的电脑快照，读取器不会使用查看器电脑的ID。"""
        reader = self.reader()
        row = reader.rows("upgrade_records")["rows"][0]
        data, *_ = reader.details("upgrade_records", row)
        self.assertEqual(data["执行电脑"]["computer_id"], self.request.computer_id)
        self.assertIn("执行电脑ID", readable_summary(data))
        self.assertIn(self.request.computer_id, readable_summary(data))
        import zipfile
        from app.storage.trace_export import export_bundle
        target = Path(self.temp.name) / "diagnostic.zip"
        export_bundle(reader, self.task_id, target)
        with zipfile.ZipFile(target) as archive:
            summary = json.loads(archive.read("summary.json"))
        self.assertEqual(summary["context"]["computer_id"], self.request.computer_id)

    def test_signer_tab_opens_only_temporary_store_and_reuses_page(self):
        """两个页真正共用一个窗口；切换不重复打开签发库，关闭释放句柄。"""
        with patch.dict(os.environ, {"CAN_AUTH_ADMIN_DATA_DIR": self.temp.name}):
            window = AdminManagerWindow(startup_check=True)
            window.tabs.setCurrentIndex(1)
        try:
            first = window.signer
            self.assertIsNotNone(first)
            self.assertEqual(first._issuance_store.path, Path(self.temp.name) / "issued_authorizations.db")
            window.tabs.setCurrentIndex(0)
            window.tabs.setCurrentIndex(1)
            self.assertIs(window.signer, first)
            self.assertTrue(first.database_path.isReadOnly())
            self.assertEqual(first.database_path.text(), str(first._issuance_store.path))
            self.assertFalse(hasattr(first, "choose_database"))
            self.assertNotIn("选择原记录库", [b.text() for b in first.findChildren(QPushButton)])
            self.assertFalse(first.sign_button.isEnabled())
        finally:
            window.close()
