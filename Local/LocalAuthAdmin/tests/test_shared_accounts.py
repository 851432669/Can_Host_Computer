"""真实签名的跨电脑账号生命周期，只使用临时私钥和数据库。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Local/CanPython_Local"))
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from app.auth.crypto import canonical_json
from admin_tool.issuer import build_document, validate_request
from issuance_store import IssuanceStore
try:
    from .store_fixture import EncryptedStoreFixture
except ImportError:
    from store_fixture import EncryptedStoreFixture


class SharedAccountTests(EncryptedStoreFixture, unittest.TestCase):
    def setUp(self):
        """两份数据库模拟两台电脑，服务器/管理员签名公钥只在进程内注入。"""
        super().setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.key = Ed25519PrivateKey.generate()
        self.verifier = patch("app.auth.crypto.load_public_key", return_value=self.key.public_key())
        self.verifier.start()
        self.clients = [LocalAuthorizationService(LocalAuthStore(self.root / f"pc-{n}.db")) for n in (1, 2)]
        self.clients[0].machine_id, self.clients[1].machine_id = "PC-ONE", "PC-TWO"
        self.store = IssuanceStore(self.root / "admin.db")
        self.latest = None

    def tearDown(self):
        """释放测试句柄，不读取或操作原管理员资料。"""
        for service in self.clients:
            service.close()
        self.store.close()
        self.verifier.stop()
        self.temp.cleanup()

    def issue(self, action="REGISTER", password="test-password", days=30, portable=True):
        """使用正式申请和签发实现，不手工复制业务分支。"""
        request_path = self.root / "request.json"
        self.clients[0].create_request(action, "shared", request_path, password=password, portable=portable)
        request = json.loads(request_path.read_text(encoding="utf-8"))
        document = build_document(request, self.key, "USER", days, self.latest)
        self.store.record_issuance(document)
        self.latest = document
        path = self.root / (document["payload"]["authorization_id"] + ".canauth.json")
        path.write_text(json.dumps(document), encoding="utf-8")
        return path, document

    def test_same_grant_installs_on_two_computers_and_requires_password(self):
        """第二台不需要生成申请；文件本身不会直接得到免密码会话。"""
        path, document = self.issue()
        self.assertNotIn("machine_id", document["payload"]["request"])
        for service in self.clients:
            self.assertEqual(service.import_authorization(path), ("IMPORT_ACCOUNT", None))
            with self.assertRaises(ValueError):
                service.login("shared", "wrong")
            session = service.login("shared", "test-password")
            self.assertEqual(session.machine_id, service.machine_id)
            service.authorize_operation(session, "flash")
            with self.assertRaisesRegex(ValueError, "管理员"):
                service.authorize_operation(session, "rollback")

    def test_extension_password_update_and_replay_rejection_on_each_computer(self):
        """更新同一份授权后两台都能使用新密码；旧文件不得覆盖当前代。"""
        original, _ = self.issue()
        for service in self.clients:
            service.import_authorization(original)
        extension, _ = self.issue("EXTEND_LICENSE", days=90)
        for service in self.clients:
            service.import_authorization(extension)
            service.login("shared", "test-password")
        reset, _ = self.issue("RESET_PASSWORD", password="new-password")
        for service in self.clients:
            service.import_authorization(reset)
            service.login("shared", "new-password")
            with self.assertRaises(ValueError):
                service.login("shared", "test-password")
            with self.assertRaisesRegex(ValueError, "版本过旧"):
                service.import_authorization(original)

    def test_tampered_grant_and_self_signed_grant_do_not_install(self):
        """权限篡改与不可信签名均在写库前拒绝。"""
        path, doc = self.issue()
        doc["payload"]["role"] = "ADMIN"
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.clients[1].import_authorization(path)
        self.assertIsNone(self.clients[1].store.user("shared"))
        import base64
        doc["signature"] = base64.b64encode(Ed25519PrivateKey.generate().sign(canonical_json(doc["payload"]))).decode()
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.clients[1].import_authorization(path)

    def test_extension_ignores_untrusted_role_and_rejects_stale_proof(self):
        """共享申请不能自行提升角色，也不能用旧证明覆盖新授权。"""
        original, _ = self.issue()
        self.clients[0].import_authorization(original)
        path = self.root / "update.json"
        self.clients[0].create_request("EXTEND_LICENSE", "shared", path)
        request = json.loads(path.read_text(encoding="utf-8"))
        request["current_role"] = "ADMIN"
        document = build_document(request, self.key, "ADMIN", 30, self.latest)
        self.assertEqual(document["payload"]["role"], "USER")
        with self.assertRaisesRegex(ValueError, "旧授权"):
            build_document(request, self.key, "ADMIN", 30, document)

    def test_missing_password_is_rejected_without_reserving_username(self):
        """之前发现的坏申请不能被登记成已注册账号。"""
        path = self.root / "request.json"
        self.clients[0].create_request("REGISTER", "shared", path, password="test")
        request = json.loads(path.read_text(encoding="utf-8"))
        del request["password"]
        with self.assertRaisesRegex(ValueError, "密码派生"):
            validate_request(request)
        self.store.ensure_registration_available("shared")

    def test_legacy_grant_is_shared_and_can_be_explicitly_upgraded(self):
        """旧canauth直接跨机安装，并继续支持管理员重新签发新版共享授权。"""
        legacy, _ = self.issue(portable=False)
        self.clients[0].import_authorization(legacy)
        self.assertEqual(self.clients[1].import_authorization(legacy), ("IMPORT_ACCOUNT", None))
        self.clients[1].login("shared", "test-password")
        shared, _ = self.issue("EXTEND_LICENSE")
        for service in self.clients:
            service.import_authorization(shared)
            service.login("shared", "test-password")

    def test_unconsumed_legacy_reset_cannot_downgrade_shared_account(self):
        """升级前留下的旧改密申请不能恢复旧机器授权或覆盖共享凭据。"""
        legacy, _ = self.issue(portable=False)
        service = self.clients[0]
        service.import_authorization(legacy)
        request_path = self.root / "legacy-reset.json"
        service.create_request("RESET_PASSWORD", "shared", request_path,
            password="stale-password", portable=False)
        old_document = build_document(json.loads(request_path.read_text(encoding="utf-8")),
            self.key, "USER", 30, self.latest)
        old_file = self.root / "stale-reset.canauth.json"
        old_file.write_text(json.dumps(old_document), encoding="utf-8")
        shared, _ = self.issue("EXTEND_LICENSE")
        service.import_authorization(shared)
        with self.assertRaisesRegex(ValueError, "不能再导入旧版"):
            service.import_authorization(old_file)
        service.login("shared", "test-password")

    def test_oversized_output_does_not_reserve_username_or_create_file(self):
        """签名封装后的大小也须符合客户端上限，避免登记不可导入的授权。"""
        from admin_tool.files import save_authorization
        request_path = self.root / "oversized-request.json"
        self.clients[0].create_request("REGISTER", "shared", request_path, password="test")
        request = json.loads(request_path.read_text(encoding="utf-8"))
        request["extra"] = "x" * (1024 * 1024)
        document = build_document(request, self.key, "USER", 30)
        target = self.root / "oversized.canauth.json"
        with self.assertRaisesRegex(ValueError, "大小上限"):
            save_authorization(document, target, self.store)
        self.assertFalse(target.exists())
        self.store.ensure_registration_available("shared")

    def test_legacy_update_inherits_signed_role_and_expiry_instead_of_request_text(self):
        """旧申请不能通过修改current字段提升管理员权限或偷偷延长密码重置期限。"""
        legacy, original = self.issue(portable=False)
        service = self.clients[0]
        service.import_authorization(legacy)
        request_path = self.root / "legacy-reset-request.json"
        service.create_request("RESET_PASSWORD", "shared", request_path, password="new-password", portable=False)
        request = json.loads(request_path.read_text(encoding="utf-8"))
        request.update(current_role="ADMIN", current_authorization_end_utc="2099-01-01T00:00:00Z",
                       current_authorization_end_bjt="2099-01-01T08:00:00+08:00")
        updated = build_document(request, self.key, "ADMIN", 3650, self.latest)
        self.assertEqual(updated["payload"]["role"], "USER")
        self.assertEqual(updated["payload"]["authorization_end_utc"], original["payload"]["authorization_end_utc"])
        self.assertEqual(updated["payload"]["request"]["current_role"], "USER")
        with self.assertRaisesRegex(ValueError, "原签发历史"):
            build_document(request, self.key, "ADMIN", 3650)
