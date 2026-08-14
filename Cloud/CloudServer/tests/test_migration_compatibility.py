"""数据库迁移元数据的兼容性回归测试。"""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest


class MigrationCompatibilityTestCase(unittest.TestCase):
    """保证迁移版本号能够写入 Alembic 默认版本表。"""

    def test_revision_ids_fit_default_alembic_column(self) -> None:
        versions_dir = Path(__file__).resolve().parents[1] / "migrations" / "versions"

        for migration_path in sorted(versions_dir.glob("*.py")):
            spec = spec_from_file_location(migration_path.stem, migration_path)
            self.assertIsNotNone(spec)
            self.assertIsNotNone(spec.loader)
            module = module_from_spec(spec)
            spec.loader.exec_module(module)

            with self.subTest(migration=migration_path.name):
                self.assertLessEqual(
                    len(module.revision),
                    32,
                    "Alembic 默认 alembic_version.version_num 只能保存 32 个字符",
                )


if __name__ == "__main__":
    unittest.main()
