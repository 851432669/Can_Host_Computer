"""原生构建边界回归；合成扩展文件，不依赖编译器，也不读取实际密钥。"""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import native_packaging as packaging
from Tools.ReleaseManager.native_archive import verify_native_archive
from Tools.ReleaseManager.native_profile import PROFILES


class NativePackagingTests(unittest.TestCase):
    def setUp(self):
        """构造真实白名单对应的假源文件和假二进制，数据全部位于临时目录。"""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.patches = [patch.object(packaging, "ROOT", self.root),
                        patch.object(packaging, "PROJECTS", {"local": ("client", "Local", "test.spec")})]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        entries = []
        for module in PROFILES["local"]:
            source = self.root / "client" / (module.replace(".", "/") + ".py")
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(b"# test source")
            relative = "build/native/local/" + module.replace(".", "/") + ".cp314-win_amd64.pyd"
            binary = self.root / relative
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(b"synthetic pyd")
            entries.append({"module": module, "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                            "binary": relative, "target": module.replace(".", "/") + ".cp314-win_amd64.pyd",
                            "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()})
        self.profile = {"format": "CAN_NATIVE_PROFILE_V1", "product": "local",
                        "python_cache_tag": sys.implementation.cache_tag, "modules": entries}
        self.path = self.root / "profile.json"
        self.path.write_text(json.dumps(self.profile), encoding="utf-8")

    def test_seal_removes_only_sensitive_bytecode_and_adds_extensions(self):
        analysis = SimpleNamespace(pure=[(m, "source.py", "PYMODULE") for m in PROFILES["local"]]
                                   + [("app.gui.main_window", "gui.py", "PYMODULE")], binaries=[], datas=[])
        packaging.seal_analysis(analysis, "local", self.path)
        self.assertEqual([p[0] for p in analysis.pure], ["app.gui.main_window"])
        self.assertEqual(len(analysis.binaries), len(PROFILES["local"]))
        self.assertTrue(all(p[2] == "EXTENSION" for p in analysis.binaries))
        self.assertEqual(analysis.datas[0][0], "app/native_profile.json")

    def test_missing_manifest_and_stale_binary_or_source_are_rejected(self):
        with self.assertRaises(ValueError):
            packaging.seal_analysis(None, "local", None)
        binary = self.root / self.profile["modules"][0]["binary"]
        original = binary.read_bytes()
        binary.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            packaging.load_profile(self.path, "local")
        binary.write_bytes(original)
        (self.root / "client/app/security/operation_policy.py").write_bytes(b"# changed")
        with self.assertRaises(ValueError):
            packaging.load_profile(self.path, "local")

    def test_profile_rejects_wrong_product_abi_whitelist_and_escape(self):
        """产品、ABI、白名单或产物路径越界的陈旧 profile 一律拒绝，不进入打包。"""
        original = self.path.read_text(encoding="utf-8")
        for change in ("product", "abi", "whitelist", "escape"):
            with self.subTest(change=change):
                document = json.loads(original)
                if change == "product":
                    document["product"] = "cloud"
                elif change == "abi":
                    document["python_cache_tag"] = "cpython-999"
                elif change == "whitelist":
                    document["modules"][0]["module"] = "app.evil.module"
                else:
                    document["modules"][0]["binary"] = "build/native/local/../../evil.pyd"
                self.path.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(ValueError):
                    packaging.load_profile(self.path, "local")
        self.path.write_text(original, encoding="utf-8")

    def test_missing_binary_on_disk_fails_closed(self):
        """配置齐全但磁盘上单个编译产物缺失：构建以 OSError 失败关闭，不在打包时回退源码。"""
        (self.root / self.profile["modules"][0]["binary"]).unlink()
        analysis = SimpleNamespace(pure=[(m, "source.py", "PYMODULE") for m in PROFILES["local"]],
                                   binaries=[], datas=[])
        with self.assertRaises(OSError):
            packaging.seal_analysis(analysis, "local", self.path)

    def test_seal_requires_all_sensitive_modules_in_analysis(self):
        """Analysis 缺少任一敏感模块即拒绝封包，防止 spec 漏配后静默退回纯 Python。"""
        analysis = SimpleNamespace(pure=[(m, "source.py", "PYMODULE") for m in PROFILES["local"][1:]],
                                   binaries=[], datas=[])
        with self.assertRaises(ValueError):
            packaging.seal_analysis(analysis, "local", self.path)

    def test_archive_rejects_missing_profile_missing_pyd_and_source_residue(self):
        """EXE 缺原生配置、缺单个扩展或残留敏感 .py 源码时拒绝，校验不降级通过。"""
        data = {"app/native_profile.json": json.dumps(self.profile).encode()}
        data.update({e["target"]: (self.root / e["binary"]).read_bytes() for e in self.profile["modules"]})

        def archive(removed=(), extra=()):
            toc = {n: None for n in data if n not in removed}
            toc.update({n: None for n in extra})
            toc["PYZ.pyz"] = None
            return SimpleNamespace(toc=toc, extract=lambda name: data[name],
                                   open_embedded_archive=lambda _: SimpleNamespace(toc={}))

        with self.assertRaisesRegex(ValueError, "原生安全配置"):
            verify_native_archive(archive(removed=("app/native_profile.json",)), "local")
        with self.assertRaisesRegex(ValueError, "缺少敏感原生模块"):
            verify_native_archive(archive(removed=(self.profile["modules"][0]["target"],)), "local")
        with self.assertRaisesRegex(ValueError, "源码或字节码"):
            verify_native_archive(archive(extra=(PROFILES["local"][0].replace(".", "/") + ".py",)), "local")

    def test_archive_rejects_same_name_python_fallback_and_bad_pyd(self):
        data = {"app/native_profile.json": json.dumps(self.profile).encode()}
        data.update({e["target"]: (self.root / e["binary"]).read_bytes() for e in self.profile["modules"]})
        bytecode = {}
        archive = SimpleNamespace(toc={**{n: None for n in data}, "PYZ.pyz": None},
            extract=lambda name: data[name], open_embedded_archive=lambda _: SimpleNamespace(toc=bytecode))
        self.assertEqual(verify_native_archive(archive, "local"), len(PROFILES["local"]))
        bytecode[PROFILES["local"][0]] = None
        with self.assertRaisesRegex(ValueError, "字节码"):
            verify_native_archive(archive, "local")
        bytecode.clear()
        data[self.profile["modules"][0]["target"]] = b"tampered"
        with self.assertRaisesRegex(ValueError, "哈希"):
            verify_native_archive(archive, "local")


if __name__ == "__main__":
    unittest.main()
