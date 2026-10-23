"""本地授权防篡改、旧延期恢复和操作前复核回归；不连接真实 CAN。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from tests.auth_fixture import TestIssuer


class AuthorizationHardeningTests(unittest.TestCase):
    def setUp(self):
        """每项用独立数据库与临时签发密钥，覆盖真实的 Ed25519 验证。"""
        self.temp = tempfile.TemporaryDirectory()
        self.service = LocalAuthorizationService(LocalAuthStore(Path(self.temp.name) / "auth.db"))
        self.issuer = TestIssuer(self.temp.name, self.service)
        self.verifier = patch("app.auth.crypto.load_public_key", return_value=self.issuer.key.public_key())
        self.verifier.start()
        self.file, self.document = self.issuer.issue()
        _, self.session = self.service.import_authorization(self.file)

    def tearDown(self):
        """关闭授权连接后清理临时文件，不触碰实际用户存储。"""
        self.service.close()
        self.verifier.stop()
        self.temp.cleanup()

    def update(self, clause, args=()):
        """仅在本项测试库内模拟派生缓存篡改。"""
        with self.service.store.connection:
            self.service.store.connection.execute("UPDATE local_users SET " + clause + " WHERE username='qa'", args)

    def test_role_and_expiry_tampering_are_rejected(self):
        """原管理员签名未变时，修改角色、延长期限均不能得到有效登录。"""
        for clause, args in (("role=?", ("ADMIN",)),
                             ("authorization_end_utc=?", ("2099-01-01T00:00:00Z",))):
            with self.subTest(field=clause):
                self.update(clause, args)
                with self.assertRaisesRegex(ValueError, "签名依据"):
                    self.service.login("qa", "temporary-password")
                self.update("role=?,authorization_end_utc=?",
                            ("USER", self.document["payload"]["authorization_end_utc"]))

    def test_signed_grant_content_tampering_is_rejected(self):
        """即使同时改缓存与签名 JSON，未持有私钥也不能伪造延期。"""
        changed = json.loads(json.dumps(self.document))
        changed["payload"]["role"] = "ADMIN"
        self.update("role=?,grant_authorization_json=?", ("ADMIN", json.dumps(changed)))
        with self.assertRaises(ValueError):
            self.service.login("qa", "temporary-password")

    def test_new_extension_keeps_signed_proof_and_password(self):
        """正常延期保存独立签名，不覆盖密码依据，原密码仍可登录。"""
        file, document = self.issuer.issue("EXTEND_LICENSE", days=30)
        self.service.import_authorization(file)
        row = self.service.store.user("qa")
        self.assertEqual(json.loads(row["grant_authorization_json"]), document)
        self.assertEqual(json.loads(row["authorization_json"]), self.document)
        self.service.login("qa", "temporary-password")
        self.service.authorize_operation(self.session, "flash")

    def test_legacy_extension_restores_original_file_without_registration(self):
        """旧延期缺失证据时拒绝；重新导入原已消费文件只补证据，不重注册、不改期限。"""
        file, document = self.issuer.issue("EXTEND_LICENSE", days=30)
        self.service.import_authorization(file)
        self.update("grant_authorization_json=NULL")
        before = self.service.store.user("qa")["authorization_end_utc"]
        with self.assertRaisesRegex(ValueError, "重新导入"):
            self.service.login("qa", "temporary-password")
        self.assertEqual(self.service.import_authorization(file), ("RESTORE_AUTHORIZATION", None))
        self.assertEqual(self.service.store.user("qa")["authorization_end_utc"], before)
        self.service.login("qa", "temporary-password")
        with self.assertRaisesRegex(ValueError, "使用过"):
            self.service.import_authorization(file)

    def test_legacy_register_is_compatible_without_migration(self):
        """旧注册无独立列时，原注册签名覆盖当前权限即可直接登录。"""
        self.update("grant_authorization_json=NULL")
        self.service.login("qa", "temporary-password")

    def test_restore_consumed_proof_after_import_deadline_does_not_extend_rights(self):
        """过了旧可导入期限仍可恢复已消费证据；只补签名，不延长原有授权。"""
        now = datetime.now(timezone.utc)
        file, _ = self.issuer.issue("EXTEND_LICENSE", days=30,
                                   import_deadline=(now+timedelta(hours=1)).isoformat())
        self.service.import_authorization(file)
        self.update("grant_authorization_json=NULL")
        before = self.service.store.user("qa")["authorization_end_utc"]
        with patch("app.auth.service.utc_now", return_value=now+timedelta(hours=2)):
            self.assertEqual(self.service.import_authorization(file), ("RESTORE_AUTHORIZATION", None))
        self.assertEqual(self.service.store.user("qa")["authorization_end_utc"], before)

    def test_invalid_session_and_revoked_session_are_rejected(self):
        """伪造/退出后的会话不能借用有效账号数据库执行设备操作。"""
        with self.assertRaises(ValueError):
            self.service.authorize_operation(replace(self.session, session_token="fake"), "flash")
        self.service.revoke_session(self.session)
        with self.assertRaises(ValueError):
            self.service.authorize_operation(self.session, "flash")

    def test_worker_thread_rechecks_role_and_expiry(self):
        """后台使用独立只读连接；登录后修改缓存或授权到期时，不放行排队任务。"""
        with ThreadPoolExecutor(max_workers=1) as executor:
            executor.submit(self.service.authorize_operation, self.session, "flash").result()
            with self.assertRaisesRegex(ValueError, "管理员"):
                executor.submit(self.service.authorize_operation, self.session, "rollback").result()
            with patch("app.auth.signed_account.datetime", wraps=datetime) as clock:
                clock.now.return_value = datetime.now(timezone.utc) + timedelta(days=10)
                with self.assertRaisesRegex(ValueError, "过期"):
                    executor.submit(self.service.authorize_operation, self.session, "flash").result()

    def test_password_reset_invalidates_existing_session(self):
        """管理员批准改密后，旧内存会话不能继续写设备。"""
        file, _ = self.issuer.issue("RESET_PASSWORD", password="new-temporary-password")
        self.service.import_authorization(file)
        with self.assertRaisesRegex(ValueError, "凭据已更新"):
            self.service.authorize_operation(self.session, "flash")

    def test_failed_import_transaction_does_not_change_permissions(self):
        """消费记录冲突时连同角色、期限一起回滚，不能留下半次导入。"""
        _, fresh = self.issuer.issue("EXTEND_LICENSE", role="ADMIN", days=30)
        payload = fresh["payload"]
        with self.assertRaises(sqlite3.IntegrityError):
            self.service.store.apply_authorization(self.document["payload"]["authorization_id"],
                payload["request"], json.dumps(fresh), payload, "2026-01-01T00:00:00Z")
        self.assertEqual(self.service.store.user("qa")["role"], "USER")
        self.service.login("qa", "temporary-password")


if __name__ == "__main__":
    unittest.main()
