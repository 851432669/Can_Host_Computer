"""原生发行包自检回归：仅合成文件与模块替身，不加载真实未知扩展。"""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from app.security import native_runtime as runtime


class NativeRuntimeTests(unittest.TestCase):
    product = "cloud"

    def setUp(self):
        """按本版白名单生成扩展替身，不调用 CAN 和账号服务。"""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        entries = []
        for module in runtime.PROFILES[self.product]:
            target = module.replace(".", "/") + ".cp314-win_amd64.pyd"
            binary = self.root / target
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(b"synthetic extension, never executed")
            entries.append({"module": module, "target": target,
                            "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()})
        self.profile = {"format": "CAN_NATIVE_PROFILE_V1", "product": self.product,
                        "python_cache_tag": sys.implementation.cache_tag, "modules": entries}
        self.path = self.root / "app/native_profile.json"
        self.save()

    def save(self):
        """覆盖测试专用配置，不修改真实发行包。"""
        self.path.write_text(json.dumps(self.profile), encoding="utf-8")

    def test_compiled_profile_and_pure_source_rejection(self):
        """只有匹配的扩展与编译标识可通过；不能静默回退源代码。"""
        with patch.object(runtime.importlib, "import_module", return_value=SimpleNamespace(__compiled__=True)):
            runtime.verify_native_runtime(self.product, root=self.root)
        with patch.object(runtime.importlib, "import_module", return_value=SimpleNamespace()):
            with self.assertRaises(RuntimeError):
                runtime.verify_native_runtime(self.product, root=self.root)

    def test_tampered_binary_rejected_before_import(self):
        """字节被改立即失败，不尝试执行该扩展。"""
        (self.root / self.profile["modules"][0]["target"]).write_bytes(b"changed")
        with patch.object(runtime.importlib, "import_module") as load:
            with self.assertRaises(RuntimeError):
                runtime.verify_native_runtime(self.product, root=self.root)
            load.assert_not_called()

    def test_missing_extension_file_fails_closed_without_import(self):
        """配置完整但磁盘上单个扩展被删除：以 OSError 原因失败关闭，且从不导入执行该模块。"""
        (self.root / self.profile["modules"][0]["target"]).unlink()
        with patch.object(runtime.importlib, "import_module") as load:
            with self.assertRaises(RuntimeError) as raised:
                runtime.verify_native_runtime(self.product, root=self.root)
            load.assert_not_called()
        self.assertIsInstance(raised.exception.__cause__, OSError)

    def test_import_failure_after_hash_match_stops_startup(self):
        """文件存在且哈希匹配但导入扩展失败：显式停止启动并保留原因链，不退回同名 Python 或跳过门禁。"""
        for failure in (ImportError("DLL 加载失败"), OSError("无法加载扩展")):
            with self.subTest(failure=failure):
                with patch.object(runtime.importlib, "import_module", side_effect=failure) as load:
                    with self.assertRaises(RuntimeError) as raised:
                        runtime.verify_native_runtime(self.product, root=self.root)
                    load.assert_called_once()
                self.assertIs(raised.exception.__cause__, failure)

    def test_missing_profile_module_and_path_traversal_fail_closed(self):
        """删白名单、改变目标路径、缺配置、产品或 ABI 不符均停止启动，不能通过改配置降级。"""
        original = json.dumps(self.profile)
        for change in ("missing", "traversal", "absent", "wrong-product", "stale-abi"):
            with self.subTest(change=change):
                self.profile = json.loads(original)
                if change == "missing":
                    self.profile["modules"].pop()
                elif change == "traversal":
                    self.profile["modules"][0]["target"] = "../outside.pyd"
                elif change == "wrong-product":
                    self.profile["product"] = "cloud" if self.product == "local" else "local"
                elif change == "stale-abi":
                    self.profile["python_cache_tag"] = "cpython-999"
                self.save()
                if change == "absent":
                    self.path.unlink()
                with self.assertRaises(RuntimeError):
                    runtime.verify_native_runtime(self.product, root=self.root)

    def test_source_development_and_profile_alignment(self):
        """源码继续可调试；两版运行白名单与发布工具的白名单保持一致。"""
        with patch.object(runtime.sys, "frozen", False, create=True):
            runtime.verify_native_runtime(self.product)
        repo = Path(__file__).resolve().parents[3]
        profiles = runpy.run_path(str(repo / "Tools/ReleaseManager/native_profile.py"))["PROFILES"]
        for edition in runtime.PROFILES:
            self.assertEqual(runtime.PROFILES[edition], profiles[edition])


if __name__ == "__main__":
    unittest.main()
