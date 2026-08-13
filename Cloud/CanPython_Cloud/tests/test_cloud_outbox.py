"""烧录数据本地优先队列测试。"""

import tempfile
import unittest
from pathlib import Path

from app.sync.outbox import CloudOutbox


class CloudOutboxTests(unittest.TestCase):
    def test_pending_event_survives_reopen_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "outbox.db"
            first = CloudOutbox(path)
            first.enqueue("event-1", "FLASH_RECORD", {"status": "SUCCEEDED"})
            first.enqueue("event-1", "FLASH_RECORD", {"status": "SUCCEEDED"})
            first.close()
            second = CloudOutbox(path)
            self.assertEqual(len(second.pending()), 1)
            second.mark_synced("event-1")
            self.assertEqual(second.pending(), [])
            second.close()


if __name__ == "__main__":
    unittest.main()
