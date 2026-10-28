"""签发加密测试隔离：内存密钥和初始化标记，不读取正式Windows凭据。"""
import secrets
from unittest.mock import patch


class EncryptedStoreFixture:
    def setUp(self):
        super().setUp()
        self.store_key = secrets.token_bytes(32)
        self.store_markers = set()
        for name, options in (
            ("load_store_key", {"return_value": self.store_key}),
            ("known_database", {"side_effect": lambda p: p in self.store_markers}),
            ("remember_database", {"side_effect": lambda p: self.store_markers.add(p)}),
        ):
            mock = patch("admin_tool.issuance_database." + name, **options)
            mock.start()
            self.addCleanup(mock.stop)
