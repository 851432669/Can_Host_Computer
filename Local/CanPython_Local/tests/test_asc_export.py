"""真实加密轨迹直接导出ASC，核对帧内容、取消及异常后的文件保护。"""
from pathlib import Path
import unittest
from unittest.mock import patch
import can
from PyQt6.QtWidgets import QApplication
from app.gui.trace_dialog import ExportThread, TraceDialog, QMessageBox
from app.storage.trace_export import export_asc
from tests.test_encrypted_audit import EncryptedAuditTests


class ASCExportTests(unittest.TestCase):
    """复用临时审计夹具，不读取真实日志，不连接CAN。"""
    setUp = EncryptedAuditTests.setUp
    tearDown = EncryptedAuditTests.tearDown
    scope = EncryptedAuditTests.scope
    store = EncryptedAuditTests.store
    record = EncryptedAuditTests.record

    @classmethod
    def setUpClass(cls):
        """离屏Qt仅检查用户入口，不操作桌面。"""
        cls.app = QApplication.instance() or QApplication([])

    def test_background_export_is_single_asc_with_original_frames(self):
        """实际后台读取独立SQLCipher连接，ASCReader可还原收发方向及原始字节。"""
        store = self.store(self.scope())
        identifier = self.record(store)
        target = Path(self.temp.name) / "frames.asc"
        job = ExportThread(store, identifier, str(target), None)
        errors, done = [], []
        job.error.connect(errors.append)
        job.done.connect(done.append)
        job.run()
        self.assertEqual(errors, [])
        self.assertEqual(done, [str(target)])
        messages = list(can.ASCReader(target))
        self.assertEqual([m.arbitration_id for m in messages], [0x600, 0x601])
        self.assertEqual([m.is_rx for m in messages], [False, True])
        self.assertEqual([bytes(m.data) for m in messages], [b"\x01\x02\x03", b"\x05\x00"])
        self.assertFalse(target.read_bytes().startswith(b"PK"))
        self.assertEqual(list(Path(self.temp.name).glob("*.*")), [target])

    def test_existing_file_is_preserved(self):
        """另存不覆盖已有文件，包括误选原始加密轨迹。"""
        store = self.store(self.scope())
        identifier = self.record(store)
        target = Path(self.temp.name) / "existing.asc"
        target.write_bytes(b"KEEP")
        with self.assertRaises(FileExistsError):
            export_asc(store, identifier, target)
        self.assertEqual(target.read_bytes(), b"KEEP")

    def test_corrupt_trace_leaves_no_partial_plaintext(self):
        """认证失败删除本次创建的输出，原始加密轨迹仍保留。"""
        store = self.store(self.scope())
        identifier = self.record(store)
        source = store.scope.directory / "traces" / identifier / "frames.enc"
        with source.open("r+b") as stream:
            stream.seek(14)
            stream.write(b"\xff\xff")
        original = source.read_bytes()
        target = Path(self.temp.name) / "bad.asc"
        with self.assertRaises(ValueError):
            export_asc(store, identifier, target)
        self.assertFalse(target.exists())
        self.assertEqual(source.read_bytes(), original)

    def test_export_ui_cancellation_has_no_side_effect(self):
        """入口只选择ASC，确认及路径任一取消都不启动导出。"""
        store = self.store(self.scope())
        dialog = TraceDialog(store, self.record(store))
        try:
            self.assertEqual(dialog.button.text(), "导出CAN报文（ASC）")
            with patch("app.gui.trace_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.No), \
                    patch("app.gui.trace_dialog.QFileDialog.getSaveFileName") as choose:
                dialog.export()
                choose.assert_not_called()
            with patch("app.gui.trace_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
                    patch("app.gui.trace_dialog.QFileDialog.getSaveFileName", return_value=("", "")) as choose:
                dialog.export()
                self.assertTrue(choose.call_args.args[2].endswith(".asc"))
                self.assertEqual(choose.call_args.args[3], "CAN报文 (*.asc)")
            self.assertIsNone(dialog.thread)
        finally:
            dialog.close()
