"""原生缓存隔离编排回归：合成源码/二进制，不运行编译器或真实密钥运算。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import native_build


class NativeCacheIsolationTests(unittest.TestCase):
    def test_modules_with_same_source_have_distinct_caches_and_verified_constants(self):
        """防止同名常量C文件缓存跨模块复用；profile只在实际常量核对通过后生成。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            modules = ("app.security.first", "app.security.second")
            environments = []
            for module in modules:
                source = root / "client" / (module.replace(".", "/") + ".py")
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_text("value = 1\n", encoding="utf-8")

            def compiler(command, **kwargs):
                """模拟链接成功，输入和实际嵌入常量始终使用当前模块的唯一测试标识。"""
                environments.append(kwargs["env"])
                self.assertIn("--disable-ccache", command)
                output = Path(next(arg.split("=", 1)[1] for arg in command if arg.startswith("--output-dir=")))
                name = Path(command[-1]).stem
                blob = output / (name + ".build/blobs/__constant.bin")
                blob.parent.mkdir(parents=True)
                blob.write_bytes((name + "-test-constants").encode())
                (output / (name + ".cp314-win_amd64.pyd")).write_bytes(b"fake-PE" + blob.read_bytes())

            with patch.object(native_build, "ROOT", root), patch.object(
                    native_build, "PROJECTS", {"local": ("client", "test", "test.spec")}), patch.object(
                    native_build, "PROFILES", {"local": modules}), patch.object(
                    native_build, "tool_environment", return_value={}), patch.object(
                    native_build.subprocess, "run", side_effect=compiler):
                manifest = native_build.compile_product("local")
            for name in ("NUITKA_CACHE_DIR", "ZIG_GLOBAL_CACHE_DIR", "ZIG_LOCAL_CACHE_DIR"):
                self.assertNotEqual(environments[0][name], environments[1][name])
            profile = json.loads(manifest.read_bytes())
            self.assertTrue(all(len(entry["constants_sha256"]) == 64 for entry in profile["modules"]))
