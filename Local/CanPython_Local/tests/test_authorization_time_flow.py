"""签名真实有效的时间故障：覆盖导入、登录与排队操作，不使用真实管理员私钥。"""
import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from app.auth.crypto import canonical_json
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from tests.auth_fixture import TestIssuer


class AuthorizationTimeFlowTests(unittest.TestCase):
    def setUp(self):
        """每项独立申请/授权/数据库，验签使用临时公钥。"""
        self.temp = tempfile.TemporaryDirectory()
        self.service = LocalAuthorizationService(LocalAuthStore(Path(self.temp.name) / "auth.db"))
        self.issuer = TestIssuer(self.temp.name, self.service)
        verifier = patch("app.auth.crypto.load_public_key", return_value=self.issuer.key.public_key())
        verifier.start()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(verifier.stop)
        self.addCleanup(self.service.close)
        self.file, self.document = self.issuer.issue()

    def resign(self, **fields):
        """变更时间后重新签名，保证拒绝发生在时间边界而非坏签名。"""
        self.document["payload"].update(fields)
        self.document["signature"] = base64.b64encode(
            self.issuer.key.sign(canonical_json(self.document["payload"]))).decode()
        self.file.write_text(json.dumps(self.document), encoding="utf-8")

    def test_future_register_does_not_consume_request_or_create_account(self):
        """预生效注册拒绝在事务之前，稍后仍可导入，不留下半次注册。"""
        now = datetime.now(timezone.utc)
        self.resign(authorization_start_utc=(now+timedelta(days=1)).isoformat())
        with self.assertRaisesRegex(ValueError, "尚未生效"):
            self.service.import_authorization(self.file)
        self.assertIsNone(self.service.store.user("qa"))
        self.assertFalse(self.service.store.authorization_used(self.document["payload"]["authorization_id"]))
        self.resign(authorization_start_utc=(now-timedelta(minutes=1)).isoformat())
        self.service.import_authorization(self.file)

    def test_signed_future_grant_rejects_login_and_queued_operation(self):
        """模拟有效延期签名把生效时间移到未来，登录及旧会话操作均应拒绝。"""
        _, session = self.service.import_authorization(self.file)
        now = datetime.now(timezone.utc)
        self.resign(authorization_start_utc=(now+timedelta(days=1)).isoformat())
        with self.service.store.connection:
            self.service.store.connection.execute(
                "UPDATE local_users SET authorization_start_utc=?,grant_authorization_json=?",
                (self.document["payload"]["authorization_start_utc"], json.dumps(self.document)))
        for action in (lambda: self.service.login("qa", "temporary-password"),
                       lambda: self.service.authorize_operation(session, "flash")):
            with self.assertRaisesRegex(ValueError, "尚未生效"):
                action()

    def test_import_deadline_requires_timezone_and_exact_end_is_expired(self):
        """可导入期限不能以无时区数据比较，也不能在结束瞬间多放行一次。"""
        self.resign(expires_at_utc="2026-01-01T00:00:00")
        with self.assertRaisesRegex(ValueError, "时间无效"):
            self.service.import_authorization(self.file)
        deadline = datetime.now(timezone.utc)
        self.resign(expires_at_utc=deadline.isoformat())
        with patch("app.auth.service.utc_now", return_value=deadline):
            with self.assertRaisesRegex(ValueError, "可导入期限"):
                self.service.import_authorization(self.file)

    def test_exact_grant_end_rejects_login_and_operation(self):
        """登录和后台复核均执行半开区间，不因界面仍登录而放行。"""
        _, session = self.service.import_authorization(self.file)
        end = datetime.fromisoformat(self.document["payload"]["authorization_end_utc"].replace("Z", "+00:00"))
        with patch("app.auth.signed_account.datetime", wraps=datetime) as clock:
            clock.now.return_value = end
            for action in (lambda: self.service.login("qa", "temporary-password"),
                           lambda: self.service.authorize_operation(session, "rollback")):
                with self.assertRaisesRegex(ValueError, "过期"):
                    action()
