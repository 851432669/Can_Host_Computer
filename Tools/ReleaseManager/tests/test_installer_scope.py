"""用户安装包范围：只有签发/日志工具，拒绝重新生成Local/Cloud安装器。"""
import unittest
from pathlib import Path
from Tools.ReleaseManager.installer import build_installer
from Tools.ReleaseManager.installer_smoke import smoke_installer


class InstallerScopeTests(unittest.TestCase):
    def test_local_and_cloud_are_rejected_before_reading_candidates(self):
        for product in ("local", "cloud"):
            with self.subTest(product=product), self.assertRaisesRegex(ValueError, "独立EXE"):
                build_installer(product, Path("not-read"))
            with self.assertRaisesRegex(ValueError, "仅签发"):
                smoke_installer(product, Path("not-read"))

    def test_installer_rejects_output_outside_build(self):
        with self.assertRaisesRegex(ValueError, "根build"):
            build_installer("viewer", Path(__file__).resolve().parents[1])
