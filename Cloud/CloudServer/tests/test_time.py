"""服务器UTC时间规范测试。"""

import unittest
from datetime import datetime, timedelta, timezone

from app.core.time import ensure_utc


class TimeTests(unittest.TestCase):
    def test_beijing_time_is_converted_to_utc(self) -> None:
        beijing = datetime(2026, 8, 14, 15, 13, tzinfo=timezone(timedelta(hours=8)))
        converted = ensure_utc(beijing)
        self.assertEqual(converted.isoformat(), "2026-08-14T07:13:00+00:00")

    def test_naive_database_time_is_treated_as_utc(self) -> None:
        converted = ensure_utc(datetime(2026, 8, 14, 7, 13))
        self.assertEqual(converted.isoformat(), "2026-08-14T07:13:00+00:00")


if __name__ == "__main__":
    unittest.main()
