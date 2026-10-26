"""异常格式本地授权文件的安全拒绝回归。

signed_payload 已有异常归一化，本文件逐类锁定边界：顶层非对象 JSON、
payload/request 不是对象、关键结构字段缺失、signature 不是合法字符串/编码，
全部必须归一化为可理解的拒绝提示，不允许未处理的
TypeError/AttributeError/KeyError 逃逸到界面层。全部使用临时密钥。
"""

import base64
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.auth.crypto import AUTHORIZATION_FORMAT, REQUEST_FORMAT, canonical_json
from app.auth.signed_account import signed_payload

USERNAME = "qa"
MACHINE_ID = "PC-FORMATTEST"


def build_payload(request=None):
    """构造除覆盖项外结构合法的授权载荷；request 缺省为完整申请。"""
    now = datetime.now(timezone.utc)
    stamp = lambda value: value.isoformat(timespec="seconds").replace("+00:00", "Z")
    return {
        "authorization_id": "auth-format-1",
        "request": request if request is not None else {
            "format": REQUEST_FORMAT, "action": "REGISTER",
            "username": USERNAME, "machine_id": MACHINE_ID,
            "password": {"salt": "salt", "hash": "hash", "iterations": 1},
        },
        "role": "USER",
        "authorized_at_utc": stamp(now), "authorized_at_bjt": stamp(now),
        "registered_at_bjt": stamp(now), "authorization_days": 7,
        "authorization_start_utc": stamp(now - timedelta(minutes=1)),
        "authorization_end_utc": stamp(now + timedelta(days=7)),
        "authorization_start_bjt": stamp(now - timedelta(minutes=1)),
        "authorization_end_bjt": stamp(now + timedelta(days=7)),
    }


class AuthorizationFormatBoundaryTests(unittest.TestCase):
    def setUp(self):
        """临时签发私钥替换验签公钥，不读取真实管理员密钥。"""
        self.key = Ed25519PrivateKey.generate()
        verifier = patch("app.auth.crypto.load_public_key", return_value=self.key.public_key())
        self.mocked = verifier.start()
        self.addCleanup(verifier.stop)

    def signed_document(self, payload):
        """按正式格式生成签名真实有效的授权文件。"""
        return {
            "format": AUTHORIZATION_FORMAT,
            "payload": payload,
            "signature": base64.b64encode(self.key.sign(canonical_json(payload))).decode(),
        }

    def test_valid_document_is_accepted(self):
        """正向对照：结构合法且签名有效的授权文件返回载荷。"""
        document = self.signed_document(build_payload())
        payload = signed_payload(json.dumps(document), USERNAME, MACHINE_ID)
        self.assertEqual(payload["role"], "USER")

    def test_non_object_top_level_json_is_rejected(self):
        """顶层不是JSON对象的文本统一安全拒绝。"""
        for text in ('[1, 2, 3]', '42', 'null', '"text"', '', 'not-json'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(text, USERNAME, MACHINE_ID)

    def test_missing_envelope_fields_are_rejected(self):
        """缺少payload或signature字段的信封安全拒绝。"""
        document = self.signed_document(build_payload())
        for field in ("payload", "signature"):
            with self.subTest(field=field):
                broken = {k: v for k, v in document.items() if k != field}
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(json.dumps(broken), USERNAME, MACHINE_ID)

    def test_payload_not_object_is_rejected(self):
        """payload不是对象时安全拒绝，即使format字段正确。"""
        document = self.signed_document(build_payload())
        document["payload"] = [1, 2, 3]
        with self.assertRaisesRegex(ValueError, "校验失败"):
            signed_payload(json.dumps(document), USERNAME, MACHINE_ID)

    def test_wrong_format_is_rejected(self):
        """format字段不是本地授权格式时安全拒绝。"""
        document = self.signed_document(build_payload())
        document["format"] = "STM32_CAN_AUTHORIZATION_OTHER"
        with self.assertRaisesRegex(ValueError, "校验失败"):
            signed_payload(json.dumps(document), USERNAME, MACHINE_ID)

    def test_signature_not_string_is_rejected(self):
        """signature不是字符串（None/数字/列表）时安全拒绝。"""
        document = self.signed_document(build_payload())
        for signature in (None, 123, ["sig"]):
            with self.subTest(signature=signature):
                broken = dict(document, signature=signature)
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(json.dumps(broken), USERNAME, MACHINE_ID)

    def test_signature_invalid_encoding_is_rejected(self):
        """signature是字符串但Base64或签名内容无效时安全拒绝。"""
        document = self.signed_document(build_payload())
        for signature in ("not-base64!!!", "", base64.b64encode(b"0" * 64).decode()):
            with self.subTest(signature=signature):
                broken = dict(document, signature=signature)
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(json.dumps(broken), USERNAME, MACHINE_ID)

    def test_request_not_object_is_rejected(self):
        """签名有效但request不是对象时安全拒绝。"""
        for request in ("request-text", [1, 2], 42, None):
            with self.subTest(request=request):
                payload = build_payload()
                payload["request"] = request
                document = self.signed_document(payload)
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(json.dumps(document), USERNAME, MACHINE_ID)

    def test_missing_structural_fields_are_rejected(self):
        """签名有效但缺少角色、期限或操作字段时安全拒绝。"""
        for field in ("role", "authorization_start_utc", "authorization_end_utc"):
            with self.subTest(field=field):
                payload = build_payload()
                del payload[field]
                document = self.signed_document(payload)
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(json.dumps(document), USERNAME, MACHINE_ID)

    def test_request_missing_fields_are_rejected(self):
        """request缺少format/username/machine_id/action时安全拒绝。"""
        for field in ("format", "username", "machine_id", "action"):
            with self.subTest(field=field):
                request = {"format": REQUEST_FORMAT, "action": "REGISTER",
                           "username": USERNAME, "machine_id": MACHINE_ID,
                           "password": {"salt": "salt", "hash": "hash", "iterations": 1}}
                del request[field]
                document = self.signed_document(build_payload(request=request))
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    signed_payload(json.dumps(document), USERNAME, MACHINE_ID)

    def test_owner_mismatch_keeps_semantics(self):
        """账号或机器不符的原语义保持：仍被拒绝且不改变提示类别。"""
        request = {"format": REQUEST_FORMAT, "action": "REGISTER",
                   "username": "other-user", "machine_id": "PC-OTHER",
                   "password": {"salt": "salt", "hash": "hash", "iterations": 1}}
        document = self.signed_document(build_payload(request=request))
        with self.assertRaisesRegex(ValueError, "校验失败"):
            signed_payload(json.dumps(document), USERNAME, MACHINE_ID)


if __name__ == "__main__":
    unittest.main()
