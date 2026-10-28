"""管理员账号唯一索引和历史迁移回归测试。"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path

from issuance_store import IssuanceStore
try:
    from .store_fixture import EncryptedStoreFixture
except ImportError:
    from store_fixture import EncryptedStoreFixture


def registration_document(username: str, machine_id: str) -> dict[str, object]:
    """生成不含密码明文的最小注册签发记录。"""
    authorization_id = str(uuid.uuid4())
    request = {
        "request_id": str(uuid.uuid4()),
        "action": "REGISTER",
        "username": username,
        "display_name": "测试用户",
        "machine_id": machine_id,
        "created_at_utc": "2026-08-10T00:00:00Z",
        "password": {"algorithm": "PBKDF2-HMAC-SHA256", "hash": "HASH"},
    }
    payload = {
        "authorization_id": authorization_id,
        "request": request,
        "role": "USER",
        "registered_at_bjt": "2026-08-10T08:00:00+08:00",
        "authorized_at_utc": "2026-08-10T00:00:00Z",
        "authorized_at_bjt": "2026-08-10T08:00:00+08:00",
        "authorization_days": 365,
        "authorization_start_utc": "2026-08-10T00:00:00Z",
        "authorization_end_utc": "2027-08-10T00:00:00Z",
        "authorization_start_bjt": "2026-08-10T08:00:00+08:00",
        "authorization_end_bjt": "2027-08-10T08:00:00+08:00",
    }
    return {"format": "TEST", "payload": payload, "signature": "TEST"}


class IssuanceStoreTest(EncryptedStoreFixture, unittest.TestCase):
    def test_registration_is_unique_ignoring_case(self) -> None:
        """另一台电脑不能用大小写变体重复注册同一个账号。"""
        with tempfile.TemporaryDirectory() as directory:
            store = IssuanceStore(Path(directory) / "issued.db")
            store.record_issuance(registration_document("Operator", "PC-ONE"))
            with self.assertRaisesRegex(ValueError, "已经注册"):
                store.ensure_registration_available("operator")
            with self.assertRaisesRegex(ValueError, "已经注册"):
                store.record_issuance(registration_document("OPERATOR", "PC-TWO"))
            count = store.connection.execute(
                "SELECT COUNT(*) FROM registered_accounts"
            ).fetchone()[0]
            self.assertEqual(count, 1)
            store.close()

    def test_existing_register_history_is_migrated(self) -> None:
        """旧版签发数据库升级后也能阻止历史账号再次注册。"""
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "issued.db"
            seed = IssuanceStore(database)
            document = registration_document("HistoryUser", "PC-OLD")
            seed.record_issuance(document)
            # 模拟旧版只有issued_authorizations表、尚无账号索引的数据库。
            seed.connection.execute("DROP TABLE registered_accounts")
            seed.connection.commit()
            seed.close()
            migrated = IssuanceStore(database)
            with self.assertRaisesRegex(ValueError, "已经注册"):
                migrated.ensure_registration_available("historyuser")
            migrated.close()


if __name__ == "__main__":
    unittest.main()
