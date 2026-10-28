"""本地授权协议回归测试：注册、登录、改密、延期和一次性授权登录。"""

from __future__ import annotations

import base64
import json
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.auth.crypto import AUTHORIZATION_FORMAT, canonical_json
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore


def utc_text(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


class LocalAuthorizationFlowTest(unittest.TestCase):
    def setUp(self) -> None:
        """仅注入本用例临时签发公钥，完整授权流程不再读取真实管理员私钥。"""
        self.private_key = Ed25519PrivateKey.generate()
        verifier = patch("app.auth.crypto.load_public_key", return_value=self.private_key.public_key())
        verifier.start()
        self.addCleanup(verifier.stop)
        self.temp = tempfile.TemporaryDirectory()
        database = Path(self.temp.name) / "auth.db"
        self.service = LocalAuthorizationService(LocalAuthStore(database))

    def tearDown(self) -> None:
        self.service.close()
        self.temp.cleanup()

    def request(self, action: str, password: str = "") -> Path:
        path = Path(self.temp.name) / f"{action}.canreq.json"
        self.service.create_request(
            action, "tester", path, portable=False, password=password, display_name="测试员"
        )
        return path

    def authorize(self, request_path: Path, extend_days: int = 30) -> Path:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        now = datetime.now(timezone.utc)
        action = request["action"]
        if action == "REGISTER":
            start, end = now, now + timedelta(days=extend_days)
            role, registered = "USER", now.isoformat()
            days = extend_days
        elif action == "EXTEND_LICENSE":
            current = datetime.fromisoformat(
                request["current_authorization_end_utc"].replace("Z", "+00:00")
            )
            start, end = max(now, current), max(now, current) + timedelta(days=extend_days)
            role, registered, days = request["current_role"], "registered", extend_days
        else:
            start = datetime.fromisoformat(
                request["current_authorization_start_utc"].replace("Z", "+00:00")
            )
            end = datetime.fromisoformat(
                request["current_authorization_end_utc"].replace("Z", "+00:00")
            )
            role = request["current_role"]
            registered = request["current_registered_at_bjt"]
            days = request["current_authorization_days"]
        payload = {
            "authorization_id": str(uuid.uuid4()),
            "request": request,
            "authorized_at_utc": utc_text(now),
            "authorized_at_bjt": now.isoformat(),
            "registered_at_bjt": registered,
            "role": role,
            "authorization_days": days,
            "authorization_start_utc": utc_text(start),
            "authorization_end_utc": utc_text(end),
            "authorization_start_bjt": start.isoformat(),
            "authorization_end_bjt": end.isoformat(),
        }
        document = {
            "format": AUTHORIZATION_FORMAT,
            "payload": payload,
            "signature": base64.b64encode(
                self.private_key.sign(canonical_json(payload))
            ).decode("ascii"),
        }
        output = Path(self.temp.name) / f"{action}.canauth.json"
        output.write_text(json.dumps(document), encoding="utf-8")
        return output

    def test_complete_offline_flow(self) -> None:
        action, session = self.service.import_authorization(
            self.authorize(self.request("REGISTER", "old-password"))
        )
        self.assertEqual(action, "REGISTER")
        self.assertEqual(session.username, "tester")
        self.assertEqual(self.service.login("tester", "old-password").username, "tester")

        action, session = self.service.import_authorization(
            self.authorize(self.request("RESET_PASSWORD", "new-password"))
        )
        self.assertEqual((action, session), ("RESET_PASSWORD", None))
        with self.assertRaises(ValueError):
            self.service.login("tester", "old-password")
        self.assertEqual(self.service.login("tester", "new-password").username, "tester")

        before = self.service.authorization_summary("tester")["authorization_end_utc"]
        action, _ = self.service.import_authorization(
            self.authorize(self.request("EXTEND_LICENSE"), extend_days=90)
        )
        after = self.service.authorization_summary("tester")["authorization_end_utc"]
        self.assertEqual(action, "EXTEND_LICENSE")
        self.assertGreater(after, before)

        login_authorization = self.authorize(self.request("LOGIN"))
        action, session = self.service.import_authorization(login_authorization)
        self.assertEqual(action, "LOGIN")
        self.assertEqual(session.username, "tester")
        with self.assertRaises(ValueError):
            self.service.import_authorization(login_authorization)


if __name__ == "__main__":
    unittest.main()
