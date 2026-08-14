"""登录账号记忆功能不得保存密码。"""

import tempfile
import unittest
from pathlib import Path

from app.cloud_auth.remembered_account import RememberedAccountStore


class RememberedAccountTests(unittest.TestCase):
    def test_only_username_is_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "remembered.json"
            store = RememberedAccountStore(path)
            store.save("tester")
            self.assertEqual(store.load(), "tester")
            content = path.read_text(encoding="utf-8")
            self.assertNotIn("password", content.casefold())


if __name__ == "__main__":
    unittest.main()
