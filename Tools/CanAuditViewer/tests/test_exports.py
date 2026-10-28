"""导出必须显式调用，源库不变，现存文件不得被覆盖。"""
import hashlib
import sqlite3
from pathlib import Path
import unittest
import can
from fixtures import AuditFixture
from viewer.jobs import export_database, ExportJob

class ExportTests(AuditFixture, unittest.TestCase):
    """临时数据验证完整数据库副本与CAN报文；不输出任何用户密钥。"""

    def test_readable_export_preserves_source_and_all_tables(self):
        """SQLCipher源只读，副本可用普通sqlite打开，包含全部元数据但不含原密钥。"""
        self.store.close()
        before = hashlib.sha256(self.store.path.read_bytes()).hexdigest()
        target = Path(self.temp.name) / "readable.db"
        export_database(self.store.path, self.scope.key, target)
        db = sqlite3.connect(str(target))
        try:
            self.assertEqual(db.execute("SELECT firmware_file_size FROM upgrade_records").fetchone()[0], 4096)
            self.assertEqual(db.execute("SELECT count(*) FROM trace_chunks").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            db.close()
        self.assertEqual(before, hashlib.sha256(self.store.path.read_bytes()).hexdigest())
        self.assertNotIn(self.scope.key, target.read_bytes())

    def test_export_refuses_existing_target_and_original_path(self):
        """所有拒绝分支都必须保留原库和现存导出文件。"""
        target = Path(self.temp.name) / "existing.db"
        target.write_bytes(b"KEEP")
        with self.assertRaises(FileExistsError):
            export_database(self.store.path, self.scope.key, target)
        self.assertEqual(target.read_bytes(), b"KEEP")
        with self.assertRaisesRegex(ValueError, "不能覆盖"):
            export_database(self.store.path, self.scope.key, self.store.path)

    def test_task_export_is_single_asc(self):
        """后台任务直接输出标准ASC，帧数/方向/原字节完整，不生成诊断ZIP。"""
        target = Path(self.temp.name) / "trace.asc"
        job = ExportJob(self.reader(), target, self.task_id)
        errors, done = [], []
        job.error.connect(errors.append)
        job.done.connect(done.append)
        job.run()
        self.assertFalse(errors)
        self.assertEqual(len(done), 1)
        messages = list(can.ASCReader(target))
        self.assertEqual(len(messages), 450)
        self.assertEqual([m.arbitration_id for m in messages[:2]], [0x580, 0x600])
        self.assertEqual([m.is_rx for m in messages[:2]], [True, False])
        self.assertEqual(bytes(messages[-1].data), bytes([449 % 256]))
        self.assertFalse(target.read_bytes().startswith(b"PK"))

if __name__ == "__main__":
    unittest.main()
