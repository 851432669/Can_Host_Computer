"""Qt文件拖入：注册/延期共用校验，已有授权验签续期，不自动签发或泄露密码派生值。"""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import QApplication
from fixtures import AuditFixture
from admin_tool.window import AdminWindow
from admin_tool.issuer import build_document
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from app.gui.popovers import PopoverMessageBox as Message


class SignerDropTests(AuditFixture, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        self.root = Path(self.temp.name)
        self.key = Ed25519PrivateKey.generate()
        public = patch("app.auth.crypto.load_public_key", return_value=self.key.public_key())
        public.start()
        self.addCleanup(public.stop)
        self.client = LocalAuthorizationService(LocalAuthStore(self.root / "client.db"))
        with patch.dict(os.environ, {"CAN_AUTH_ADMIN_DATA_DIR": self.temp.name}):
            self.window = AdminWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.client.close()
        self.app.processEvents()
        super().tearDown()

    def make_request(self, action="REGISTER", *, portable=True):
        path = self.root / (action + ".canreq.json")
        self.client.create_request(action, "drop-user", path, password="test-password", portable=portable)
        return path

    def issue(self, *, portable=True):
        path = self.make_request(portable=portable)
        doc = build_document(json.loads(path.read_text(encoding="utf-8")), self.key, "USER", 30)
        self.window._issuance_store.record_issuance(doc)
        grant = self.root / "original.canauth.json"
        grant.write_text(json.dumps(doc), encoding="utf-8")
        self.client.import_authorization(grant)
        return grant, doc

    def drop(self, path):
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        area = self.window.centralWidget()
        enter = QDragEnterEvent(QPoint(20, 20), Qt.DropAction.CopyAction, mime,
                               Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(area, enter)
        self.assertTrue(enter.isAccepted())
        event = QDropEvent(QPointF(20, 20), Qt.DropAction.CopyAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(area, event)
        self.assertTrue(event.isAccepted())

    def test_registration_drop_previews_without_reading_key_or_writing_ledger(self):
        path = self.make_request()
        with patch("admin_tool.window.load_signing_key", side_effect=AssertionError("拖入不能读私钥")):
            self.drop(path)
        self.assertEqual(self.window._request["action"], "REGISTER")
        self.assertTrue(self.window.sign_button.isEnabled())
        self.assertEqual(self.window._issuance_store.connection.execute("SELECT count(*) FROM issued_authorizations").fetchone()[0], 0)
        password = json.loads(path.read_text(encoding="utf-8"))["password"]
        self.assertNotIn(password["hash"], self.window.preview.toPlainText())
        self.assertNotIn(password["salt"], self.window.preview.toPlainText())

    def test_extension_request_drop_loads_existing_extension_flow(self):
        self.issue()
        self.drop(self.make_request("EXTEND_LICENSE"))
        self.assertEqual(self.window._request["action"], "EXTEND_LICENSE")
        self.assertTrue(self.window.valid_days.isEnabled())
        self.assertFalse(self.window.role.isEnabled())

    def renew(self, *, portable):
        original, doc = self.issue(portable=portable)
        before = original.read_bytes()
        self.drop(original)
        self.assertEqual(self.window._request["action"], "EXTEND_LICENSE")
        self.assertFalse(self.window.role.isEnabled())
        self.window.valid_days.setValue(60)
        output = self.root / "renewed.canauth.json"
        with patch.object(Message, "question", return_value=Message.StandardButton.Yes), \
                patch.object(Message, "information"), patch("admin_tool.window.load_signing_key", return_value=self.key), \
                patch("admin_tool.window.QFileDialog.getSaveFileName", return_value=(str(output), "")) as dialog:
            self.window.sign_request()
        self.assertTrue(output.is_file())
        self.assertIn("_延期.canauth.json", dialog.call_args.args[2])
        renewed = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(renewed["payload"]["role"], doc["payload"]["role"])
        self.assertGreater(renewed["payload"]["authorization_end_utc"], doc["payload"]["authorization_end_utc"])
        self.assertEqual(original.read_bytes(), before)
        self.client.import_authorization(output)
        self.client.login("drop-user", "test-password")

    def test_signed_v2_grant_can_be_dropped_and_renewed_with_same_password(self):
        self.renew(portable=True)

    def test_signed_legacy_v1_grant_can_be_dropped_and_renewed(self):
        self.renew(portable=False)

    def test_invalid_json_clears_previous_request_and_disables_signing(self):
        self.drop(self.make_request())
        bad = self.root / "bad.json"
        bad.write_text("[]", encoding="utf-8")
        with patch.object(Message, "critical") as error:
            self.drop(bad)
        error.assert_called_once()
        self.assertIsNone(self.window._request)
        self.assertFalse(self.window.sign_button.isEnabled())
        self.assertEqual(self.window.request_path.text(), "")

    def test_tampered_grant_is_rejected_before_any_signing_key_access(self):
        path, doc = self.issue()
        doc["payload"]["role"] = "ADMIN"
        path.write_text(json.dumps(doc), encoding="utf-8")
        with patch.object(Message, "critical"), patch("admin_tool.window.load_signing_key", side_effect=AssertionError("不能读私钥")):
            self.drop(path)
        self.assertIsNone(self.window._request)
        self.assertFalse(self.window.sign_button.isEnabled())

    def test_stale_grant_cannot_be_renewed_after_other_issuance(self):
        path, doc = self.issue()
        self.drop(path)
        updated = build_document(self.window._request, self.key, "USER", 1, doc)
        self.window._issuance_store.record_issuance(updated)
        with patch.object(Message, "question", return_value=Message.StandardButton.Yes), \
                patch.object(Message, "critical") as error, \
                patch("admin_tool.window.load_signing_key", side_effect=AssertionError("旧文件不能读私钥")):
            self.window.sign_request()
        self.assertIn("更新授权", error.call_args.args[2])

    def test_remote_urls_and_multiple_files_are_not_accepted(self):
        for urls in ([QUrl("https://example.invalid/request.json")],
                     [QUrl.fromLocalFile(str(self.make_request())), QUrl.fromLocalFile(str(self.root / "second.json"))]):
            mime = QMimeData()
            mime.setUrls(urls)
            event = QDragEnterEvent(QPoint(20, 20), Qt.DropAction.CopyAction, mime,
                                   Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(self.window.centralWidget(), event)
            self.assertFalse(event.isAccepted())
