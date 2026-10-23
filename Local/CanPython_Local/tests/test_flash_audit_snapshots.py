"""每次烧写身份快照：初次连接无UID、后续换板/换版本、失败及历史不可变回归。"""
import inspect
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from app.storage.audit import LocalAuditStore
from app.storage.flash_snapshot import FlashAuditRequest, append_flash_record
from app.gui.workers import OperationWorker

INFO = {"uid": "00112233445566778899AABB", "flash_kb": 128, "hardware_major": 1,
        "hardware_minor": 0, "protocol_version": 1, "app_version_code": 1_000_006}
META = {"firmware_path": "new.hex", "firmware_file_name": "new.hex",
        "firmware_file_format": "HEX", "firmware_file_size": 4096,
        "firmware_sha256": "a" * 64, "firmware_crc32": 123,
        "firmware_app_version_code": 1_000_007, "key_id": "TEST-KEY"}


class FlashAuditSnapshotTests(unittest.TestCase):
    """所有数据在临时SQLite中，绝不打开用户现有审计库。"""

    def setUp(self):
        """复现用户连接时未识别、同一会话已有未知历史的真实路径。"""
        self.folder = tempfile.TemporaryDirectory()
        self.store = LocalAuditStore(Path(self.folder.name) / "test.db")
        self.session = self.store.start_session(
            "PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000, "未识别", {}, "tester")
        self.legacy = self.store.start_upgrade(self.session, {**META, "firmware_file_name": "old.hex"}, "tester")
        self.store.finish_upgrade(self.legacy, True, elapsed_seconds=1)
        self.request = FlashAuditRequest(self.store.path, self.session, "tester",
                                        "PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000)
        self.legacy_row = tuple(self.store.connection.execute(
            "SELECT * FROM upgrade_records WHERE upgrade_id=?", (self.legacy,)).fetchone())
        self.session_row = tuple(self.store.connection.execute(
            "SELECT * FROM connection_sessions WHERE session_id=?", (self.session,)).fetchone())

    def tearDown(self):
        """关闭审计连接后才清理测试数据。"""
        self.store.close()
        self.folder.cleanup()

    def _query(self, **kwargs):
        """两版沿用各自查询签名，Local始终按当前账号过滤。"""
        if "operator_username" in inspect.signature(self.store.query_usage_logs).parameters:
            kwargs["operator_username"] = "tester"
        return self.store.query_usage_logs(**kwargs)

    def _unchanged(self):
        """比较完整历史行和初始连接行，不能通过补写旧会话来修复新记录。"""
        self.assertEqual(self.legacy_row, tuple(self.store.connection.execute(
            "SELECT * FROM upgrade_records WHERE upgrade_id=?", (self.legacy,)).fetchone()))
        self.assertEqual(self.session_row, tuple(self.store.connection.execute(
            "SELECT * FROM connection_sessions WHERE session_id=?", (self.session,)).fetchone()))

    def test_new_flash_has_fresh_uid_and_old_unknown_stays_unknown(self):
        """新记录从本次快照取UID；旧未知记录不能因新设备到来被补成新UID。"""
        new = append_flash_record(self.request, "App 模式", INFO, META)
        self.store.finish_upgrade(new, True, elapsed_seconds=2)
        rows = {row["firmware"]: row for row in self._query()["rows"]}
        self.assertEqual(rows["new.hex"]["hardware_id"], INFO["uid"])
        self.assertEqual(rows["old.hex"]["hardware_id"], "未知")
        self.assertEqual(rows["new.hex"]["device_name"], "STM32F103CBT6")
        self.assertEqual(self._query(hardware_id=INFO["uid"])["total"], 1)
        self._unchanged()

    def test_each_flash_freezes_its_own_device_and_app_version(self):
        """同一CAN连接换板或改版本后，每条记录仍引用各自快照，不受后续变化影响。"""
        first = append_flash_record(self.request, "App 模式", INFO, META)
        self.store.finish_upgrade(first, True, elapsed_seconds=2)
        changed = {**INFO, "uid": "AABBCCDDEEFF001122334455", "app_version_code": 2_001_003}
        second = append_flash_record(self.request, "Boot 模式", changed,
                                     {**META, "firmware_file_name": "second.hex"})
        self.store.finish_upgrade(second, False, "通信中断")
        rows = {row["firmware"]: row for row in self._query()["rows"]}
        self.assertEqual(rows["new.hex"]["hardware_id"], INFO["uid"])
        self.assertEqual(rows["second.hex"]["hardware_id"], changed["uid"])
        frozen = self.store.connection.execute(
            "SELECT app_version_code FROM upgrade_device_snapshots WHERE upgrade_id=?", (first,)).fetchone()
        self.assertEqual(frozen[0], INFO["app_version_code"])
        if hasattr(self.store, "cloud_flash_snapshot"):
            self.assertEqual(self.store.cloud_flash_snapshot(first, "PC")["app_version_before"], "1_0_6")
            self.assertEqual(self.store.cloud_flash_snapshot(second, "PC")["device_uid"], changed["uid"])
            self.assertEqual(self.store.cloud_flash_snapshot(second, "PC")["app_version_before"], "2_1_3")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.connection.execute(
                "UPDATE upgrade_device_snapshots SET stm32_uid=? WHERE upgrade_id=?",
                (changed["uid"], first))
        self.store.connection.rollback()
        self._unchanged()

    def test_invalid_identity_cannot_create_a_flash_record(self):
        """缺字段、空UID、全零UID都不能产生新烧写记录。"""
        for invalid in ({}, {**INFO, "uid": ""}, {**INFO, "uid": "0" * 24},
                        {**INFO, "hardware_major": None}):
            with self.subTest(snapshot=invalid):
                with self.assertRaises(ValueError):
                    append_flash_record(self.request, "App 模式", invalid, META)
        self.assertEqual(self._query()["total"], 1)
        self._unchanged()

    def test_failed_uid_query_never_calls_flash_or_creates_new_unknown_row(self):
        """工作线程的只读预检失败时，不能进入擦除/写入，更不能保存一条未知UID烧录记录。"""
        with patch("app.gui.workers.CanBootHost") as factory:
            host = factory.return_value
            host.detect_current_slot.return_value = "App 模式"
            host.get_device_info.return_value = {"uid": None}
            worker = OperationWorker("flash", "pcan", "PCAN_USBBUS1", 125000,
                                     "new.hex", self.request, authorization_check=lambda op: None)
            failed, started = [], []
            worker.failed.connect(failed.append)
            worker.audit_started.connect(started.append)
            worker.run()
            host.flash.assert_not_called()
            host.prepare_update.assert_not_called()
            self.assertEqual(host.get_device_info.call_count, 3)
            self.assertIn("本次尚未开始烧录", failed[0])
            self.assertFalse(started)
        self.assertEqual(self._query()["total"], 1)
        self._unchanged()

    def test_snapshot_is_committed_before_first_flash_call(self):
        """持久记录和完整设备快照必须先提交，之后才允许启动真正升级流程。"""
        with patch("app.gui.workers.CanBootHost") as factory, \
             patch("app.gui.workers.collect_firmware_audit", return_value=META):
            host = factory.return_value
            host.detect_current_slot.return_value = "App 模式"
            host.get_device_info.return_value = INFO
            started, failed = [], []
            worker = OperationWorker("flash", "pcan", "PCAN_USBBUS1", 125000,
                                     "new.hex", self.request, authorization_check=lambda op: None)
            worker.audit_started.connect(started.append)
            worker.failed.connect(failed.append)
            def flash_called(*_args, **_kwargs):
                """独立GUI连接已能读到提交的本次快照，不能只保留在工作线程内存里。"""
                self.assertEqual(len(started), 1)
                value = self.store.connection.execute(
                    "SELECT stm32_uid FROM upgrade_device_snapshots WHERE upgrade_id=?",
                    (started[0]["upgrade_id"],)).fetchone()
                self.assertEqual(value[0], INFO["uid"])
            host.flash.side_effect = flash_called
            worker.run()
            self.assertFalse(failed)
            host.flash.assert_called_once()
        self._unchanged()

    def test_snapshot_insert_failure_rolls_back_both_inserts(self):
        """第二条快照写入失败时，前面的任务插入也回滚，不能留下一条未知UID记录。"""
        with self.assertRaises(sqlite3.IntegrityError):
            append_flash_record(self.request, "App 模式", {**INFO, "can_channel_info": None}, META)
        self.assertEqual(self._query()["total"], 1)
        self.assertEqual(self.store.connection.execute(
            "SELECT COUNT(*) FROM upgrade_device_snapshots").fetchone()[0], 0)
        self._unchanged()

    def test_storage_failure_also_prevents_flash(self):
        """保存失败不能悄悄继续烧写；旧记录及旧会话完全保持原样。"""
        with patch("app.gui.workers.CanBootHost") as factory, \
             patch("app.gui.workers.collect_firmware_audit", return_value=META), \
             patch("app.gui.workers.append_flash_record", side_effect=sqlite3.OperationalError("locked")):
            host = factory.return_value
            host.detect_current_slot.return_value = "App 模式"
            host.get_device_info.return_value = INFO
            worker = OperationWorker("flash", "pcan", "PCAN_USBBUS1", 125000,
                                     "new.hex", self.request, authorization_check=lambda op: None)
            failed = []
            worker.failed.connect(failed.append)
            worker.run()
            self.assertIn("无法保存本次设备信息", failed[0])
            host.flash.assert_not_called()
        self._unchanged()


if __name__ == "__main__":
    unittest.main()

