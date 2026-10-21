"""本地审计记录转换为云端幂等烧录快照的测试。"""

import tempfile
import unittest
from pathlib import Path

from app.storage.audit import LocalAuditStore


class CloudFlashSnapshotTests(unittest.TestCase):
    def test_finished_record_builds_server_payload(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = LocalAuditStore(Path(folder) / "history.db")
            session_id = store.start_session(
                "PEAK PCAN", "pcan", "PCAN_USBBUS1", 125000,
                "App 模式，当前运行 App A",
                {
                    "uid": "00112233445566778899AABB", "flash_kb": 128,
                    "app_version_code": 1_002_003,
                    "boot_version_code": 2_000_001,
                },
                "tester",
            )
            upgrade_id = store.start_upgrade(session_id, {
                "firmware_path": "D:/CAN_App_B.bin",
                "firmware_file_name": "CAN_App_B.bin",
                "firmware_file_format": "BIN",
                "firmware_file_size": 4096,
                "firmware_sha256": "a" * 64,
                "firmware_crc32": 1,
                "firmware_app_version_code": 1_003_000,
                "key_id": "KEY-01",
            }, "tester")
            store.finish_upgrade(upgrade_id, True, elapsed_seconds=2.5)
            payload = store.cloud_flash_snapshot(upgrade_id, "PC-001")
            self.assertIsNotNone(payload)
            self.assertEqual(payload["event_id"], upgrade_id)
            self.assertEqual(payload["source_slot"], "A")
            self.assertEqual(payload["target_slot"], "B")
            self.assertEqual(
                payload["hardware_info"]["upgrade_strategy"],
                "PRIMARY_SECONDARY_SWAP",
            )
            self.assertEqual(payload["app_version_before"], "1_2_3")
            self.assertEqual(payload["app_version_after"], "1_3_0")
            self.assertNotIn("boot_version", payload["hardware_info"])
            self.assertEqual(payload["status"], "SUCCEEDED")
            self.assertEqual(payload["duration_seconds"], 2.5)
            self.assertTrue(payload["started_at"].endswith("Z"))
            self.assertTrue(payload["completed_at"].endswith("Z"))
            # 即使虚拟设备字段齐全，直接上传与重启补传也必须排除其记录。
            store.connection.execute(
                "UPDATE connection_sessions SET interface_name='Virtual CAN', backend='virtual'"
            )
            store.connection.commit()
            self.assertIsNone(store.cloud_flash_snapshot(upgrade_id, "PC-001"))
            self.assertEqual(store.cloud_flash_snapshots("PC-001"), [])
            store.close()


if __name__ == "__main__":
    unittest.main()
