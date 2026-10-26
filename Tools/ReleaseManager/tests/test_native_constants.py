"""原生常量门禁负向回归：合成字节，不执行扩展、不接触真实固件密钥。"""
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager.native_constants import verify_embedded_constants


class NativeConstantsTests(unittest.TestCase):
    def setUp(self):
        """只构造测试常量/PE替身，复现缓存串入另一模块常量仍能链接的情况。"""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.build = self.root / "module.build"
        (self.build / "blobs").mkdir(parents=True)
        self.blob = self.build / "blobs/__constant.bin"
        self.binary = self.root / "module.pyd"

    def test_matching_embedded_blob_returns_digest(self):
        """正确嵌入仅返回摘要，不把常量内容写入公共清单。"""
        import hashlib
        expected = b"current-module-test-only-constants"
        self.blob.write_bytes(expected)
        self.binary.write_bytes(b"synthetic-PE" + expected + b"trailing")
        self.assertEqual(verify_embedded_constants(self.binary, self.build),
                         hashlib.sha256(expected).hexdigest())

    def test_wrong_module_constants_fail_closed(self):
        """即使编译/链接成功，另一模块的常量区也必须停止生成可发布配置。"""
        self.blob.write_bytes(b"expected-test-module")
        self.binary.write_bytes(b"synthetic-PE-other-module-constants")
        with self.assertRaisesRegex(ValueError, "常量与本次编译不一致"):
            verify_embedded_constants(self.binary, self.build)

    def test_empty_or_missing_blob_never_passes(self):
        """不接受空串总能匹配二进制的退化判断；缺失生成文件同样失败。"""
        self.binary.write_bytes(b"synthetic-PE")
        with self.assertRaises(OSError):
            verify_embedded_constants(self.binary, self.build)
        self.blob.write_bytes(b"")
        with self.assertRaises(ValueError):
            verify_embedded_constants(self.binary, self.build)
