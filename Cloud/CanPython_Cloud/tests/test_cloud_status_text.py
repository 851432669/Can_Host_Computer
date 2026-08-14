"""云端协议状态中文显示测试。"""

import unittest

from app.cloud_auth.status_text import review_status_text


class CloudStatusTextTests(unittest.TestCase):
    def test_pending_review_is_shown_in_chinese(self) -> None:
        self.assertEqual(review_status_text("PENDING_REVIEW"), "等待审核")

    def test_unknown_status_is_preserved(self) -> None:
        self.assertEqual(review_status_text("FUTURE_STATUS"), "FUTURE_STATUS")


if __name__ == "__main__":
    unittest.main()
