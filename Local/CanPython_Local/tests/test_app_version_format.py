"""App 型号_主版本_次版本的多位数显示及查询边界回归测试。"""
import unittest

from app.domain.protocol import CAN_ID_COMMAND
from app.domain.version import format_version_code
from app.services.bootloader import CanBootHost


class AppVersionFormatTests(unittest.TestCase):
    def test_multiple_digit_fields_and_no_leading_zero(self):
        """各段独立显示，20_20_20 和 2_15_128 均不得被截断或补零。"""
        for code, text in ((1000000, "1_0_0"), (1001002, "1_1_2"),
                           (20020020, "20_20_20"), (2015128, "2_15_128"),
                           (4294967295, "4294_967_295")):
            with self.subTest(code=code):
                self.assertEqual(format_version_code(code), text)

    def test_unknown_and_overflow_are_not_valid_versions(self):
        """零是未知版本保留值，拒绝负数、超范围和非整数。"""
        for value in (0, -1, 4294967296, None, "1000000", True):
            self.assertEqual(format_version_code(value), "未知")

    def test_boot_query_only_fetches_app_version(self):
        """Boot 模式查询只读取硬件和 App 版本，不再发送 Boot 版本片段查询。"""
        host = CanBootHost.__new__(CanBootHost)
        calls = []
        def part(request_id, number):
            """模拟分片应答，记录每次查询以验证不出现旧第 5 片。"""
            calls.append((request_id, number))
            return {0: (128 << 24) | 1, 1: 1, 2: 2, 3: 3, 4: 20020020}[number]
        host._device_info_part = part
        result = host.get_device_info("Boot 模式")
        self.assertEqual(result["app_version_code"], 20020020)
        self.assertNotIn("boot_version_code", result)
        self.assertEqual(calls, [(CAN_ID_COMMAND, part) for part in range(5)])


if __name__ == "__main__":
    unittest.main()
