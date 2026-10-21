"""验证解锁、只读、全部字段关联与分页，不操作真实用户库。"""
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch
from fixtures import AuditFixture
from viewer.repository import AuditReader, discover_databases
from app.storage.trace_reader import page_frames

class RepositoryTests(AuditFixture, unittest.TestCase):
    """源库由真实SQLCipher创建，查看器不得恢复/回填/覆盖它。"""

    def test_read_only_and_no_recovery(self):
        """查看进行中的逻辑会话，不会像业务仓库那样恢复为中断。"""
        reader = self.reader()
        self.assertEqual(reader.username, self.scope.username)
        self.assertEqual(reader.rows("connection_sessions")["total"], 1)
        self.assertIsNone(reader.one("connection_sessions", "session_id", self.session)["disconnected_epoch_ms"])
        with self.assertRaises(Exception):
            reader.connection.execute("UPDATE upgrade_records SET result='FAILED'")
        self.assertEqual(self.store.connection.execute(
            "SELECT result FROM upgrade_records").fetchone()[0], "SUCCESS")

    def test_complete_details_and_literal_search(self):
        """原始固件大小、UID、适配器、波特率、步骤和块都可查看。"""
        reader = self.reader()
        result = reader.rows("upgrade_records", keyword="100%")
        self.assertEqual(result["total"], 1)
        self.assertEqual(reader.rows("upgrade_records", keyword="nothing%")["total"], 0)
        row = result["rows"][0]
        data, task, session, warning = reader.details("upgrade_records", row)
        self.assertEqual(task, self.task_id)
        self.assertEqual(session, self.session)
        self.assertFalse(warning)
        self.assertEqual(data["设备快照"]["stm32_uid"], "00112233445566778899AABB")
        self.assertEqual(data["设备快照"]["bitrate"], 125000)
        self.assertEqual(data["烧录记录"]["firmware_file_size"], 4096)
        self.assertEqual(len(data["完整任务"]["steps"]), 2)
        self.assertEqual(reader.rows("trace_steps", fixed={"task_id":task})["rows"][0]["sequence"], 0)
        self.assertEqual(reader.rows("operation_events", fixed={"session_id":session})["total"], 3)

    def test_frame_pagination_and_context_check(self):
        """450帧分三页，失败不能把损坏数据继续显示为正常。"""
        reader = self.reader()
        self.assertEqual(len(page_frames(reader, self.task_id, 1)["rows"]), 200)
        self.assertEqual(len(page_frames(reader, self.task_id, 3)["rows"]), 50)
        self.assertEqual(page_frames(reader, self.task_id, 99)["page"], 3)
        path = self.scope.directory / "traces" / self.task_id / "frames.enc"
        raw = bytearray(path.read_bytes())
        raw[-1] ^= 1
        path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "损坏"):
            page_frames(reader, self.task_id)

    def test_missing_or_wrong_user_key_does_not_create_fallback(self):
        """原DPAPI失败不能悄悄生成另一把密钥或明文替代库。"""
        original = (self.scope.directory / "key.dpapi").read_bytes()
        with patch("viewer.repository.unprotect", side_effect=OSError("wrong user")):
            with self.assertRaisesRegex(ValueError, "原Windows"):
                AuditReader(self.store.path)
        self.assertEqual(original, (self.scope.directory / "key.dpapi").read_bytes())
        with self.assertRaises(ValueError):
            AuditReader(self.scope.directory / "missing.db")

    def test_legacy_and_unsupported_files(self):
        """旧明文库只读兼容；不把账号库或其他SQLite库误识别为审计库。"""
        path = Path(self.temp.name) / "legacy.db"
        db = sqlite3.connect(str(path))
        db.execute("CREATE TABLE upgrade_records(upgrade_id TEXT PRIMARY KEY, result TEXT)")
        db.execute("INSERT INTO upgrade_records VALUES('old','FAILED')")
        db.commit()
        db.close()
        reader = AuditReader(path)
        try:
            self.assertIsNone(reader.scope)
            self.assertEqual(reader.rows("upgrade_records")["total"], 1)
        finally:
            reader.close()
        empty = Path(self.temp.name) / "other.db"
        db = sqlite3.connect(str(empty))
        db.execute("CREATE TABLE other(value TEXT)")
        db.commit()
        db.close()
        with self.assertRaisesRegex(ValueError, "不是支持"):
            AuditReader(empty)

    def test_session_archive_and_discovery(self):
        """连接归档也能查看详情；自动扫描只枚举约定目录的库路径。"""
        self.store.finish_session(self.session, "主动断开")
        reader = self.reader()
        row = reader.rows("connection_sessions")["rows"][0]
        data, task, session, warning = reader.details("connection_sessions", row)
        self.assertEqual(task, self.session)
        self.assertEqual(session, self.session)
        self.assertFalse(warning)
        self.assertEqual(data["连接会话"]["disconnect_reason"], "主动断开")
        self.assertIn(self.store.path.resolve(), discover_databases())

    def test_cloud_local_copy_and_source_unchanged(self):
        """Cloud客户端的本机加密库同样可读，查看不要求云端或修改主库。"""
        from types import SimpleNamespace
        from app.storage.account_scope import account_scope
        from app.storage.audit import LocalAuditStore
        scope = account_scope(SimpleNamespace(username="Cloud测试", user_id="cloud-user"),
                              "cloud", "https://test.invalid")
        store = LocalAuditStore(scope=scope)
        try:
            store.start_session("PEAK PCAN", "pcan", "CAN1", 125000, "App 模式", {}, "Cloud测试")
            reader = AuditReader(store.path)
            try:
                self.assertEqual(reader.username, "Cloud测试")
                self.assertEqual(reader.scope.key, scope.key)
                self.assertIsNone(reader.rows("connection_sessions")["rows"][0]["disconnected_epoch_ms"])
            finally:
                reader.close()
        finally:
            store.close()

if __name__ == "__main__":
    unittest.main()
