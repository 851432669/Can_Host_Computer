"""旧canauth共享回归：真实签名、两份电脑状态、不取消密码和期限校验。"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from tests.auth_fixture import TestIssuer


class LegacySharingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.clients = [LocalAuthorizationService(LocalAuthStore(self.root / f"pc-{n}.db")) for n in (1, 2)]
        self.first, self.second = self.clients
        self.first.machine_id, self.second.machine_id = "OLD-PC", "NEW-PC"
        self.issuer = TestIssuer(self.root, self.first)
        verifier = patch("app.auth.crypto.load_public_key", return_value=self.issuer.key.public_key())
        verifier.start()
        self.addCleanup(verifier.stop)

    def tearDown(self):
        for service in self.clients:
            service.close()
        self.temp.cleanup()

    def register(self):
        file, doc = self.issuer.issue()
        self.first.import_authorization(file)
        return file, doc

    def test_old_register_import_keeps_signature_and_requires_password(self):
        file, doc = self.register()
        self.assertEqual(self.second.import_authorization(file), ("IMPORT_ACCOUNT", None))
        with self.assertRaises(ValueError):
            self.second.login("qa", "wrong")
        session = self.second.login("qa", "temporary-password")
        self.assertEqual(session.machine_id, "NEW-PC")
        self.assertEqual(self.second.store.user("qa")["machine_id"], "OLD-PC")
        self.assertEqual(json.loads(self.second.store.user("qa")["authorization_json"]), doc)
        self.second.authorize_operation(session, "flash")

    def test_legacy_extension_requires_original_credentials_then_works(self):
        register, _ = self.register()
        extension, _ = self.issuer.issue("EXTEND_LICENSE", days=60)
        with self.assertRaisesRegex(ValueError, "先导入原注册或改密"):
            self.second.import_authorization(extension)
        self.second.import_authorization(register)
        self.second.import_authorization(extension)
        self.second.login("qa", "temporary-password")
        self.assertEqual(self.second.store.user("qa")["authorization_days"], 60)

    def test_legacy_password_reset_can_install_on_new_computer(self):
        self.register()
        reset, _ = self.issuer.issue("RESET_PASSWORD", password="updated-password")
        self.assertEqual(self.second.import_authorization(reset), ("IMPORT_ACCOUNT", None))
        self.second.login("qa", "updated-password")
        with self.assertRaises(ValueError):
            self.second.login("qa", "temporary-password")

    def test_expired_and_tampered_old_grants_do_not_install(self):
        for options in ({"days": -1}, {"import_deadline": "2020-01-01T00:00:00Z"}, {}):
            with self.subTest(options=options):
                file, doc = self.issuer.issue(**options)
                if not options:
                    doc["payload"]["role"] = "ADMIN"
                    file.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.second.import_authorization(file)
                self.assertIsNone(self.second.store.user("qa"))

    def test_stored_legacy_account_uses_current_execution_id(self):
        self.register()
        self.first.machine_id = "NEW-PC"
        session = self.first.login("qa", "temporary-password")
        self.first.authorize_operation(session, "flash")
        self.assertEqual(session.machine_id, "NEW-PC")
