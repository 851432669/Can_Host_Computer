"""本地授权文件大小边界回归。

覆盖：1 MiB 上限的 bytes 精度（上限-1/上限/上限+1）、stat 竞态下读取仍有界、
中文内容按字节而非字符计数、拒绝后原文件保持不变。
全部使用临时目录与临时签发密钥，不读取真实账号库或管理员私钥。
"""

import base64
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import mock_open, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.auth.crypto import AUTHORIZATION_FORMAT, canonical_json
from app.auth.input_limits import (
    MAX_AUTHORIZATION_FILE_BYTES,
    read_authorization_limited,
)
from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from tests.auth_fixture import TestIssuer


class AuthorizationSizeLimitTests(unittest.TestCase):
    def setUp(self):
        """每个用例独立的数据库与临时签发密钥，覆盖真实 Ed25519 验证。"""
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.service = LocalAuthorizationService(LocalAuthStore(self.folder / "auth.db"))
        self.issuer = TestIssuer(self.folder, self.service)
        self.verifier = patch("app.auth.crypto.load_public_key",
                              return_value=self.issuer.key.public_key())
        self.verifier.start()

    def tearDown(self):
        self.service.close()
        self.verifier.stop()
        self.temp.cleanup()

    def build_padded_document(self, target_bytes):
        """构造签名有效、总大小逼近目标字节数的授权文件（兼容余量对照）。"""
        request_file = self.folder / "request.json"
        self.service.create_request("REGISTER", "qa", request_file, portable=False, password="temporary-password")
        request = json.loads(request_file.read_text(encoding="utf-8"))
        now = datetime.now(timezone.utc)
        stamp = lambda value: value.isoformat(timespec="seconds").replace("+00:00", "Z")
        payload = {"authorization_id": "auth-size-1", "request": request, "role": "USER",
                   "authorized_at_utc": stamp(now), "authorized_at_bjt": stamp(now),
                   "registered_at_bjt": stamp(now), "authorization_days": 7,
                   "authorization_start_utc": stamp(now - timedelta(minutes=1)),
                   "authorization_end_utc": stamp(now + timedelta(days=7)),
                   "authorization_start_bjt": stamp(now - timedelta(minutes=1)),
                   "authorization_end_bjt": stamp(now + timedelta(days=7)),
                   "note": ""}
        document = {"format": AUTHORIZATION_FORMAT, "payload": payload,
                    "signature": base64.b64encode(
                        self.issuer.key.sign(canonical_json(payload))).decode()}
        text = json.dumps(document, ensure_ascii=False)
        # 用ASCII填充逼近目标：签名覆盖payload，填充必须在签名前加入。
        payload["note"] = "x" * max(0, target_bytes - len(text) - 8)
        document["signature"] = base64.b64encode(
            self.issuer.key.sign(canonical_json(payload))).decode()
        return json.dumps(document, ensure_ascii=False)

    def test_valid_authorization_within_limit_imports(self):
        """正向对照：合法授权文件正常导入。"""
        file, _ = self.issuer.issue()
        self.assertEqual(self.service.import_authorization(file)[0], "REGISTER")

    def test_large_valid_authorization_just_under_limit_imports(self):
        """接近1 MiB但未超限的合法授权仍可导入，说明上限留有兼容余量。"""
        text = self.build_padded_document(MAX_AUTHORIZATION_FILE_BYTES - 512)
        self.assertLess(len(text.encode("utf-8")), MAX_AUTHORIZATION_FILE_BYTES)
        target = self.folder / "near-limit.canauth.json"
        target.write_text(text, encoding="utf-8")
        self.assertEqual(self.service.import_authorization(target)[0], "REGISTER")

    def test_oversize_file_rejected_and_preserved(self):
        """超过1 MiB的文件拒绝导入，原文件字节保持不变。"""
        target = self.folder / "oversize.canauth.json"
        target.write_bytes(b'{"padding": "' + b"a" * (MAX_AUTHORIZATION_FILE_BYTES + 64) + b'"}')
        before = target.read_bytes()
        with self.assertRaisesRegex(ValueError, "授权文件过大"):
            self.service.import_authorization(target)
        self.assertEqual(target.read_bytes(), before)

    def test_stat_race_still_rejected_by_bounded_read(self):
        """stat 报小而实际文件超大时，有界读取仍拒绝（读取不依赖stat）。"""
        target = self.folder / "race.canauth.json"
        target.write_bytes(b"a" * (MAX_AUTHORIZATION_FILE_BYTES + 2048))
        fake = SimpleNamespace(st_size=8)
        with patch.object(Path, "stat", return_value=fake):
            with self.assertRaisesRegex(ValueError, "授权文件过大"):
                self.service.import_authorization(target)
            # 上限内文件在 stat 被干扰时仍可正常读取。
            small = self.folder / "small.json"
            small.write_text('{"ok": true}', encoding="utf-8")
            self.assertEqual(read_authorization_limited(small), '{"ok": true}')

    def test_size_counted_in_bytes_not_characters(self):
        """大小按字节计数：中文内容在字符数未达上限时按3字节/字判定超限。"""
        # 350000个汉字约1050000字节（>1 MiB），但字符数远小于上限值。
        chinese = "密" * (MAX_AUTHORIZATION_FILE_BYTES // 3 + 1)
        self.assertLess(len(chinese), MAX_AUTHORIZATION_FILE_BYTES)
        target = self.folder / "chinese.json"
        target.write_text(chinese, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "授权文件过大"):
            read_authorization_limited(target)

    def test_bounded_read_exact_boundary(self):
        """读取边界精确：上限-1与上限字节成功，上限+1字节拒绝。"""
        for size, accepted in ((MAX_AUTHORIZATION_FILE_BYTES - 1, True),
                               (MAX_AUTHORIZATION_FILE_BYTES, True),
                               (MAX_AUTHORIZATION_FILE_BYTES + 1, False)):
            with self.subTest(size=size):
                target = self.folder / f"boundary-{size}.bin"
                target.write_bytes(b"a" * size)
                if accepted:
                    self.assertEqual(len(read_authorization_limited(target)), size)
                else:
                    with self.assertRaisesRegex(ValueError, "授权文件过大"):
                        read_authorization_limited(target)

    def test_actual_read_request_is_bounded_even_if_stat_is_small(self):
        """监视真实 read 参数，整份读完再判断大小的退化实现必须被本用例发现。"""
        cap = MAX_AUTHORIZATION_FILE_BYTES
        stream = mock_open(read_data=b"x" * (cap + 2))
        with patch("app.auth.input_limits.open", stream, create=True), patch.object(
                Path, "stat", return_value=SimpleNamespace(st_size=1)):
            with self.assertRaisesRegex(ValueError, "授权文件过大"):
                read_authorization_limited(Path("synthetic.json"))
        stream().read.assert_called_once_with(cap + 1)


if __name__ == "__main__":
    unittest.main()
