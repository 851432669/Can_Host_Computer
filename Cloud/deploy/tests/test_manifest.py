"""迁移清单模块测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


DEPLOY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEPLOY_ROOT))

from common.manifest import (  # noqa: E402
    build_manifest,
    compare_table_counts,
    verify_manifest,
)


def _sample_bundle(tmp_path: Path) -> Path:
    (tmp_path / "database.sql").write_text("CREATE TABLE demo(id INT);", encoding="utf-8")
    (tmp_path / "table_counts.tsv").write_text(
        "users\t2\nflash_records\t3\n", encoding="utf-8"
    )
    (tmp_path / "alembic_version.txt").write_text("0008_account_revision\n", encoding="utf-8")
    (tmp_path / "license_private_key.pem").write_text("PRIVATE-KEY", encoding="utf-8")
    return tmp_path


class ManifestTests(unittest.TestCase):
    def test_build_and_verify_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bundle = _sample_bundle(Path(directory))
            manifest = build_manifest(bundle)
            (bundle / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
            )

            result = verify_manifest(bundle)
            self.assertEqual(result["alembic_version"], "0008_account_revision")
            self.assertEqual(result["table_counts"], {"flash_records": 3, "users": 2})
            self.assertEqual(
                set(result["files"]),
                {
                    "database.sql",
                    "table_counts.tsv",
                    "alembic_version.txt",
                    "license_private_key.pem",
                },
            )

    def test_verify_rejects_modified_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bundle = _sample_bundle(Path(directory))
            manifest = build_manifest(bundle)
            (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            original = (bundle / "database.sql").read_text(encoding="utf-8")
            (bundle / "database.sql").write_text("X" * len(original), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "摘要不一致"):
                verify_manifest(bundle)

    def test_verify_rejects_parent_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bundle = _sample_bundle(Path(directory))
            manifest = build_manifest(bundle)
            manifest["files"]["../outside.sql"] = manifest["files"].pop("database.sql")
            (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "不安全"):
                verify_manifest(bundle)

    def test_compare_table_counts_reports_difference(self) -> None:
        expected = {"users": 2, "flash_records": 3}
        actual = {"users": 2, "flash_records": 2}

        with self.assertRaisesRegex(ValueError, "flash_records"):
            compare_table_counts(expected, actual)


if __name__ == "__main__":
    unittest.main()
