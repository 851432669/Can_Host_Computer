"""云端烧录记录组合筛选测试。"""

import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.models.flash_record import FlashRecord
from app.db.models.organization import Organization
from app.db.models.user import User
from app.repositories.flash_records import FlashRecordRepository


class FlashRecordFiltersTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.db = Session(engine)
        self.db.add(Organization(id=1, name="Default"))
        self.db.add(User(
            id=1, organization_id=1, public_id="user-1", username="Alice_Engineer",
            username_normalized="alice_engineer", display_name="Alice",
            password_hash="hash", role="USER", status="ACTIVE",
        ))
        start = datetime(2026, 8, 14, 1, 0, tzinfo=timezone.utc)
        self.db.add_all([
            self._record(1, "Alice_Engineer", "A" * 24, "SUCCEEDED", start),
            self._record(2, "Bob", "B" * 24, "FAILED", start + timedelta(hours=2)),
        ])
        self.db.commit()

    @staticmethod
    def _record(identifier, operator, uid, status, started_at):
        return FlashRecord(
            id=identifier, event_id=f"00000000-0000-0000-0000-{identifier:012d}",
            public_id=f"record-{identifier}", operator_user_id=1,
            operator_username=operator, device_uid=uid,
            can_adapter="PCAN", can_channel="CAN1", can_bitrate=125000,
            hardware_info={}, firmware_file_name="app.bin",
            firmware_file_format="BIN", firmware_file_size=1024,
            firmware_sha256="a" * 64, status=status,
            duration_seconds=1 if status == "SUCCEEDED" else -1,
            started_at=started_at,
        )

    def test_operator_uid_status_and_time_can_be_combined(self) -> None:
        repository = FlashRecordRepository(self.db)
        start = datetime(2026, 8, 14, 0, 30, tzinfo=timezone.utc)
        end = datetime(2026, 8, 14, 1, 30, tzinfo=timezone.utc)
        items, total = repository.search(
            device_uid="A" * 24, operator_username="alice",
            status="SUCCEEDED", started_from=start, started_to=end,
            offset=0, limit=20,
        )
        self.assertEqual(total, 1)
        self.assertEqual(items[0].operator_username, "Alice_Engineer")

    def test_operator_search_is_case_insensitive_and_partial(self) -> None:
        items, total = FlashRecordRepository(self.db).search(
            device_uid=None, operator_username="ENGINEER", status=None,
            started_from=None, started_to=None, offset=0, limit=20,
        )
        self.assertEqual(total, 1)
        self.assertEqual(items[0].device_uid, "A" * 24)


if __name__ == "__main__":
    unittest.main()
