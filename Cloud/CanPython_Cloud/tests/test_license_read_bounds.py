"""Cloud 输入内存边界回归；直接监视读取次数和参数，不只检查最后报错。"""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, mock_open, patch
from app.cloud_auth.crypto import MAGIC, MAX_LICENSE_BLOB_BYTES, decrypt_license
from app.cloud_auth.input_limits import read_license_limited


class LicenseReadBoundsTests(unittest.TestCase):
    def test_incomplete_header_never_reaches_public_key_parser(self):
        """截断头在解析任何定长字段前拒绝，不能靠错误公钥或struct异常偶然通过。"""
        header = MAGIC + b"x" * 64
        with patch("app.cloud_auth.crypto.X25519PublicKey") as parser:
            parser.from_public_bytes.side_effect = AssertionError("不应解析不完整文件头")
            for size in (0, 7, 8, 20, 40, 60, 71):
                with self.subTest(size=size):
                    with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                        decrypt_license(header[:size], Mock(), Mock(), "machine")
            parser.from_public_bytes.assert_not_called()

    def test_file_read_is_limit_plus_one_not_unbounded(self):
        """账号/旧版/显式路径共用读取器，最多读取上限加一后拒绝。"""
        cap = MAX_LICENSE_BLOB_BYTES
        stream = mock_open(read_data=b"x" * (cap + 2))
        with patch("app.cloud_auth.input_limits.open", stream, create=True), patch.object(
                Path, "stat", return_value=SimpleNamespace(st_size=1)):
            with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
                read_license_limited(Path("synthetic.canlic"))
        stream().read.assert_called_once_with(cap + 1)

    def test_oversized_bytes_never_reach_crypto_or_json(self):
        """已取得 blob 入口在任何 DH、AESGCM 或 JSON 解析前拒绝超限。"""
        private, public = Mock(), Mock()
        with patch("app.cloud_auth.crypto.AESGCM") as cipher, patch(
                "app.cloud_auth.crypto.json.loads") as parse:
            with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
                decrypt_license(b"x" * (MAX_LICENSE_BLOB_BYTES + 1), private, public, "machine")
        private.exchange.assert_not_called()
        cipher.assert_not_called()
        parse.assert_not_called()
