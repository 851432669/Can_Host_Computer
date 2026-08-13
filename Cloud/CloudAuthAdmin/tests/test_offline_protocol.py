"""防止签发端与上位机端的离线授权协议发生无意偏差。"""

import sys
import unittest
from pathlib import Path


ADMIN_ROOT = Path(__file__).resolve().parents[1]
CLOUD_ROOT = ADMIN_ROOT.parent
sys.path.insert(0, str(ADMIN_ROOT))
sys.path.insert(0, str(CLOUD_ROOT / "CanPython_Cloud"))

from offline_protocol import (  # noqa: E402
    AUTHORIZATION_FORMAT,
    REQUEST_FORMAT,
    canonical_json,
)
from app.auth.crypto import (  # noqa: E402
    AUTHORIZATION_FORMAT as CLIENT_AUTHORIZATION_FORMAT,
    REQUEST_FORMAT as CLIENT_REQUEST_FORMAT,
    canonical_json as client_canonical_json,
)


class OfflineProtocolTests(unittest.TestCase):
    def test_format_versions_match_client(self) -> None:
        self.assertEqual(REQUEST_FORMAT, CLIENT_REQUEST_FORMAT)
        self.assertEqual(AUTHORIZATION_FORMAT, CLIENT_AUTHORIZATION_FORMAT)

    def test_canonical_bytes_match_client(self) -> None:
        payload = {"账号": "operator", "version": 1, "role": "USER"}
        self.assertEqual(canonical_json(payload), client_canonical_json(payload))


if __name__ == "__main__":
    unittest.main()
