"""服务器共享许可证生命周期使用SQLite临时库和临时签名密钥。"""
import unittest
from unittest.mock import patch
from datetime import timedelta
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
import app.db.models
from app.db.base import Base
from app.db.models.organization import Organization
from app.db.models.user import User
from app.db.models.license import RegistrationApplication, OfflineLicense
from app.core.security import hash_password
from app.core.time import utc_now
from app.services.account_license_issuer import issue_account
from app.services.account_license import decode_account_license
from app.schemas.registration import RegistrationApply
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class SharedAccountIssuerTests(unittest.TestCase):
    def setUp(self):
        """BigInteger自增只在本测试会话赋值，不修改生产MySQL映射。"""
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.key = Ed25519PrivateKey.generate()
        self.signer = patch("app.services.account_license_issuer.license_private_key", return_value=self.key)
        self.signer.start()
        @event.listens_for(self.db, "before_flush")
        def assign_ids(db, _context, _instances):
            for obj in db.new:
                if isinstance(obj, OfflineLicense) and obj.id is None:
                    obj.id = max([r.id for r in db.scalars(select(OfflineLicense))] or [0]) + 1
        now = utc_now()
        self.db.add(Organization(id=1, name="Default"))
        self.user = User(id=1, public_id="shared-user", organization_id=1, username="shared",
            username_normalized="shared", display_name="test", role="USER", status="ACTIVE",
            password_hash=hash_password("test-password"), authorization_starts_at=now,
            authorization_expires_at=now+timedelta(days=30))
        self.db.add(self.user)
        self.application = RegistrationApplication(id=1, public_id="registration", user_id=1,
            machine_id="", machine_name="", machine_public_key_pem="", claim_token_digest="test")
        self.db.add(self.application)
        self.db.commit()

    def tearDown(self):
        """释放内存数据库，无需生产配置或生产私钥。"""
        self.db.close()
        self.engine.dispose()
        self.signer.stop()

    def issue(self, reuse=False):
        """统一走服务器正式签发路径。"""
        record = issue_account(self.db, self.user, self.application, "USER",
            self.user.authorization_starts_at, self.user.authorization_expires_at, reuse=reuse)
        self.db.commit()
        return record

    def test_new_computer_login_reuses_same_generation(self):
        """连续跨机登录不应互相撤销离线授权。"""
        first = self.issue(reuse=True)
        second = self.issue(reuse=True)
        self.assertEqual(first.public_id, second.public_id)
        self.assertEqual(self.user.authorization_generation, 1)
        payload, _state = decode_account_license(first.encrypted_blob, self.key.public_key())
        self.assertNotIn("machine_id", payload)

    def test_password_or_term_update_advances_generation_and_revokes_old(self):
        """管理员更新仍推进账号代数，旧签名文件不能冒充最新授权。"""
        first = self.issue()
        self.user.password_hash = hash_password("new-password")
        second = self.issue()
        self.assertEqual(first.status, "REVOKED")
        self.assertNotEqual(first.public_id, second.public_id)
        self.assertEqual(self.user.authorization_generation, 2)

    def test_registration_no_longer_requires_machine_identity(self):
        """账号注册可只提供账号、姓名和密码。"""
        request = RegistrationApply(username="shared", display_name="test", password="test-password")
        self.assertEqual(request.machine_id, "")
        self.assertEqual(request.machine_public_key_pem, "")

    def test_online_logins_on_two_computers_and_without_computer_id_share_one_grant(self):
        """完整认证门面返回相同授权，各电脑保留独立会话，不因登录互相撤销。"""
        from app.services.auth import AuthService
        from app.schemas.auth import LoginRequest
        service = AuthService(self.db)
        service.audit.add = lambda **_kwargs: None
        with patch("app.services.authorization_state.license_private_key", return_value=self.key):
            responses = [service.login(LoginRequest(username="shared", password="test-password",
                machine_public_id=computer, account_license=True), None)
                for computer in ("PC-ONE", "PC-TWO", None)]
        self.assertEqual(len({r.access_token for r in responses}), 3)
        self.assertEqual(len({r.license_base64 for r in responses}), 1)
        self.assertEqual(self.user.authorization_generation, 1)
        from app.db.models.session import LoginSession
        no_machine = self.db.scalar(select(LoginSession).where(LoginSession.machine_public_id.is_(None)))
        with patch("app.services.authorization_state.license_private_key", return_value=self.key):
            heartbeat = service.heartbeat(no_machine)
        self.assertEqual(heartbeat.license_base64, responses[-1].license_base64)

    def test_legacy_account_without_start_does_not_reissue_on_every_login(self):
        """兼容旧账号空开始时间，不用每次登录的now创建相互撤销的新授权。"""
        from app.services.auth import AuthService
        from app.schemas.auth import LoginRequest
        self.user.authorization_starts_at = None
        self.db.commit()
        service = AuthService(self.db)
        service.audit.add = lambda **_kwargs: None
        with patch("app.services.authorization_state.license_private_key", return_value=self.key):
            first = service.login(LoginRequest(username="shared", password="test-password", account_license=True), None)
            second = service.login(LoginRequest(username="shared", password="test-password", account_license=True), None)
        self.assertEqual(first.license_base64, second.license_base64)
        self.assertEqual(self.user.authorization_generation, 1)

    def test_reactivation_of_upgraded_legacy_account_keeps_shared_format(self):
        """撤销后的历史共享记录仍是格式依据，不重新读取原电脑公钥。"""
        from app.services.license_issuer import LicenseIssuer
        self.application.machine_id = "legacy-PC"
        old = self.issue()
        old.status = "REVOKED"
        self.user.authorization_generation += 1
        self.db.commit()
        record = LicenseIssuer(self.db).issue(self.user, self.application, "USER",
            self.user.authorization_starts_at, self.user.authorization_expires_at)
        self.db.commit()
        self.assertEqual(record.machine_id, "")
        decode_account_license(record.encrypted_blob, self.key.public_key())

    def test_login_issuance_rechecks_revocation_under_account_lock(self):
        """并发撤销不能因登录前已校验密码而继续签发ACTIVE共享文件。"""
        from app.services.errors import BusinessError
        first = self.issue()
        self.user.status = "DISABLED"
        self.user.authorization_generation += 1
        self.db.commit()
        with self.assertRaises(BusinessError):
            self.issue(reuse=True)
        self.assertEqual(self.db.scalar(select(OfflineLicense.id)), first.id)
