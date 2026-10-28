"""安装目录布局：DB与EXE并列，兼容上一加密位置，不单独选择DB。"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from admin_tool import issuance_paths as paths


class StorePathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "自选安装目录 with spaces"
        self.home.mkdir()
        self.previous = self.root / "profile/CanHostComputer/Admin/data/issued_authorizations.db"
        self.previous.parent.mkdir(parents=True)
        self.stack = []
        self.stack.append(patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "profile")}))
        self.stack.append(patch.object(paths, "__file__", str(self.root / "source/admin_tool/issuance_paths.py")))
        self.stack.append(patch.object(sys, "frozen", True, create=True))
        self.stack.append(patch.object(sys, "executable", str(self.home / "Admin.exe")))
        self.stack.append(patch.object(paths, "known_database", return_value=False))
        for item in self.stack:
            item.start()
            self.addCleanup(item.stop)
        os.environ.pop("CAN_AUTH_ADMIN_DATA_DIR", None)

    def test_frozen_database_is_beside_selected_program_not_appdata_or_working_directory(self):
        self.assertEqual(paths.default_database_path(), self.home / "issued_authorizations.db")

    def test_source_entry_uses_admin_directory(self):
        with patch.object(sys, "frozen", False):
            self.assertEqual(paths.default_database_path(), self.root / "source/issued_authorizations.db")

    def test_previous_appdata_cipher_library_is_preferred_to_old_plain_history(self):
        self.previous.write_bytes(b"encrypted SQLCipher fixture")
        legacy = self.root / "source/data/issued_authorizations.db"
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(b"SQLite format 3\0plaintext history")
        self.assertEqual(paths.legacy_candidates(), [self.previous])

    def test_previous_install_directory_hint_takes_precedence(self):
        self.previous.write_bytes(b"old encrypted fixture")
        source = self.root / "previous-install/issued_authorizations.db"
        source.parent.mkdir()
        source.write_bytes(b"current encrypted fixture")
        (self.home / "legacy-issuance-path.txt").write_text(str(source), encoding="utf-16")
        self.assertEqual(paths.legacy_candidates(), [source])

    def test_missing_previous_library_without_backup_does_not_become_empty_history(self):
        with patch.object(paths, "known_database", return_value=True), self.assertRaisesRegex(ValueError, "禁止创建空库"):
            paths.legacy_candidates()

    def test_previous_encrypted_backup_can_be_migrated_when_main_file_missing(self):
        backup = self.previous.parent / "backups/issued_authorizations.latest.db"
        backup.parent.mkdir()
        backup.write_bytes(b"encrypted backup fixture")
        self.assertEqual(paths.legacy_candidates(), [backup])
