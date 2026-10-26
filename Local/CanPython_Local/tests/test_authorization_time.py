"""时间边界纯函数回归；不读取账号、不连接 CAN。"""
from datetime import datetime, timedelta, timezone
import unittest
from app.security.authorization_time import parse_instant, validate_window


class AuthorizationTimeTests(unittest.TestCase):
    def test_invalid_or_timezone_free_values_fail_closed(self):
        """拒绝错类型、日期缩写、非法日历与 UTC 换算溢出，不泄漏原生异常。"""
        for value in (None, 0, True, [], {}, "", "NaN", "2026-01-01",
                      "2026-01-01T00:00:00", "2026-02-30T00:00:00Z",
                      "0001-01-01T00:00:00+08:00", "9999-12-31T23:59:59-08:00"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "时间无效"):
                parse_instant(value)

    def test_utc_and_offset_are_equivalent(self):
        """保留历史 Z 与明确时区偏移，不能把北京时间当作 UTC。"""
        self.assertEqual(parse_instant("2026-01-01T08:00:00+08:00"),
                         parse_instant("2026-01-01T00:00:00Z"))

    def test_interval_is_start_inclusive_end_exclusive(self):
        """开始瞬间有效；结束瞬间与结束之后都必须拒绝。"""
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        for current, allowed in ((start-timedelta(microseconds=1), False), (start, True),
                                 (end-timedelta(microseconds=1), True), (end, False),
                                 (end+timedelta(microseconds=1), False)):
            with self.subTest(now=current):
                if allowed:
                    validate_window(start.isoformat(), end.isoformat(), now=current)
                else:
                    with self.assertRaises(ValueError):
                        validate_window(start.isoformat(), end.isoformat(), now=current)

    def test_reversed_or_empty_interval_rejected_even_without_clock_check(self):
        """展示/证据恢复也不能接受起止反转；仅允许跳过“当前是否有效”判断。"""
        for start, end in (("2026-01-02T00:00:00Z", "2026-01-01T00:00:00Z"),
                           ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z")):
            with self.assertRaisesRegex(ValueError, "起止时间"):
                validate_window(start, end, check_time=False)
