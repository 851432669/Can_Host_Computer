"""发行输入上限和异常结构修复回归：临时合成文件，拒绝后不执行发行程序。"""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import mock_open, patch
sys.path[:0] = [str(Path(__file__).resolve().parents[3]), str(Path(__file__).resolve().parent)]
from Tools.ReleaseManager.input_limits import read_limited
from Tools.ReleaseManager.integrity import MAX_MANIFEST_BYTES, manifest_bytes, validate_manifest
from Tools.ReleaseManager.manifest_signature import verify_signature
from manifest_fixture import build_release_tree, write_keypair


class ReleaseInputLimitsTests(unittest.TestCase):
    def setUp(self):
        """每项测试独立目录/临时密钥，不读取管理员或正式发布文件。"""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.document, self.manifest = build_release_tree(self.root)
        self.key, _, self.public = write_keypair(self.root)

    def test_shared_reader_never_uses_unbounded_read(self):
        """同时守住清单4MiB和签名4096字节上限，统计真实 read 参数。"""
        for limit in (MAX_MANIFEST_BYTES, 4096):
            with self.subTest(limit=limit):
                stream = mock_open(read_data=b"x" * (limit + 2))
                with patch.object(Path, "open", stream):
                    with self.assertRaisesRegex(ValueError, "过大"):
                        read_limited(self.manifest, limit, "输入过大")
                stream().read.assert_called_once_with(limit + 1)

    def test_grown_manifest_is_rejected_despite_small_stat(self):
        """模拟检查后增长：不依赖 stat 快照，超限内容不能送进 JSON。"""
        self.manifest.write_bytes(b" " * (MAX_MANIFEST_BYTES + 1))
        with patch.object(Path, "stat", return_value=SimpleNamespace(st_size=1)):
            with self.assertRaisesRegex(ValueError, "清单过大"):
                manifest_bytes(self.manifest)

    def test_grown_signature_is_rejected_despite_small_stat(self):
        """有效签名加空白至4097字节，stat报小也必须按过大拒绝而不是验签通过。"""
        import base64
        raw = self.manifest.read_bytes()
        envelope = {"format": "CAN_DESKTOP_RELEASE_SIGNATURE_V1",
                    "signature": base64.b64encode(self.key.sign(raw)).decode("ascii")}
        encoded = json.dumps(envelope).encode()
        signature = self.root / "signature.json"
        signature.write_bytes(encoded + b" " * (4097 - len(encoded)))
        with patch.object(Path, "stat", return_value=SimpleNamespace(st_size=1)):
            with self.assertRaisesRegex(ValueError, "签名校验失败") as caught:
                verify_signature(raw, signature, self.public)
        self.assertIn("过大", str(caught.exception.__cause__))

    def test_nonobject_signature_has_friendly_failure(self):
        """列表/null/数字/文本信封均失败关闭，不泄漏 AttributeError。"""
        signature = self.root / "signature.json"
        for value in ([], None, 42, "text"):
            with self.subTest(value=value):
                signature.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "签名校验失败"):
                    verify_signature(self.manifest.read_bytes(), signature, self.public)

    def test_manifest_schema_type_errors_are_value_errors(self):
        """异常清单结构和文件条目统一拒绝，不把 KeyError/TypeError 带到调用层。"""
        values = [[], None, {}, {**self.document, "version": 123},
                  {**self.document, "git_commit": []}, {**self.document, "files": [{}, {}, {}]}]
        for value in values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_manifest(json.dumps(value).encode())
