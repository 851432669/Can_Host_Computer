"""许可证运行目录和北京时间显示规则测试。"""

import tempfile
import unittest
from pathlib import Path

from app.cloud_auth.display import beijing_text
from app.cloud_auth.paths import runtime_license_path


class CloudPathsAndTimeTests(unittest.TestCase):
    def test_source_runtime_license_is_next_to_main_file(self) -> None:
        path = runtime_license_path(executable=False)
        self.assertEqual(path.name, "offline.canlic")
        self.assertEqual(path.parent.name, "CanPython_Cloud")

    def test_beijing_text_has_no_iso_separators(self) -> None:
        value = beijing_text("2026-08-12T00:00:00Z")
        self.assertEqual(value, "2026-08-12 08:00:00")
        self.assertNotIn("T", value)
        self.assertNotIn("Z", value)


if __name__ == "__main__":
    unittest.main()
