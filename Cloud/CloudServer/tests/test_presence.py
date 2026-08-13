"""登录会话在线状态的时间边界测试。"""

import unittest
from datetime import timedelta

from app.core.time import utc_now
from app.services.presence import session_is_online


class PresenceTests(unittest.TestCase):
    def test_recent_active_session_is_online(self) -> None:
        now = utc_now()
        self.assertTrue(session_is_online(now - timedelta(seconds=30), None, now))

    def test_timeout_or_revoked_session_is_offline(self) -> None:
        now = utc_now()
        self.assertFalse(session_is_online(now - timedelta(seconds=61), None, now))
        self.assertFalse(session_is_online(now, now, now))


if __name__ == "__main__":
    unittest.main()
