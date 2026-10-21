"""发布包系统DLL边界回归，不修改Windows系统目录。"""
import unittest
from build_support import prune_windows_platform_dlls


class PackagingPlatformTests(unittest.TestCase):
    def test_system_replacements_are_excluded(self):
        """不能把外部ICU及API兼容桩放到包根目录覆盖Windows实现。"""
        entries = [
            ("icuuc.dll", "external/icuuc.dll", "BINARY"),
            ("icudt78.dll", "external/icudt78.dll", "BINARY"),
            ("api-ms-win-core-file-l1-1-0.dll", "external/shim.dll", "BINARY"),
            ("PyQt6/Qt6/bin/Qt6Core.dll", "python/Qt6Core.dll", "BINARY"),
            ("drivers/zlg/icuuc.dll", "vendor/icuuc.dll", "DATA"),
        ]
        self.assertEqual(prune_windows_platform_dlls(entries), entries[-2:])


if __name__ == "__main__":
    unittest.main()

