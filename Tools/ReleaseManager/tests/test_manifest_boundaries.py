"""发行清单负向边界回归：路径白名单、大小/哈希声明与资源上限，全部位于临时目录。

保护点是 integrity.validate_manifest（纯结构校验）与 verify_manifest（对照磁盘）两级门禁：
结构不符必须在读取任何范围外文件之前拒绝；合法格式但值不符在磁盘核对阶段拒绝。"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from Tools.ReleaseManager.integrity import manifest_bytes, validate_manifest, verify_manifest
from manifest_fixture import build_release_tree, write_manifest


class ManifestBoundaryTests(unittest.TestCase):
    def setUp(self):
        """搭建三款合成 EXE 的最小发行目录；替身字节绝不会被当作程序执行。"""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.document, self.manifest = build_release_tree(self.root)

    def reload(self):
        """重写清单文件，保证后续校验读取的就是当前 document 内容。"""
        return write_manifest(self.root, self.document)

    def test_non_whitelist_paths_rejected_before_file_access(self):
        """UNC、盘符、点段等非精确白名单路径在结构阶段拒绝；目标文件不存在也先报范围外，
        证明没有先去读范围外文件（若先读会抛 FileNotFoundError 而非 ValueError）。"""
        names = ("//server/share/tool.exe", "\\\\server\\share\\tool.exe",
                 "/absolute/path.exe", "Local/CanPython_Local/dist/./CAN升级上位机_Local_v1.2.0.exe",
                 "Local/CanPython_Local/dist/sub/../CAN升级上位机_Local_v1.2.0.exe")
        real_open = Path.open

        def manifest_only(path, *args, **kwargs):
            """结构拒绝前只允许读取本用例清单，不允许先访问目标或范围外文件。"""
            if path != self.manifest:
                raise AssertionError("不应读取范围外目标文件")
            return real_open(path, *args, **kwargs)

        for name in names:
            with self.subTest(name=name):
                self.document["files"][0]["path"] = name
                manifest = self.reload()
                with patch.object(Path, "open", manifest_only), patch(
                        "Tools.ReleaseManager.integrity.file_hash") as digest:
                    with self.assertRaisesRegex(ValueError, "范围外路径"):
                        verify_manifest(manifest, root=self.root)
                    digest.assert_not_called()

    def test_size_and_hash_format_rejected_at_schema_stage(self):
        """大小为 0/负数/bool/浮点、SHA256 长度或字符非法都在结构阶段拒绝，不进入文件核对。"""
        original = json.loads(json.dumps(self.document))
        cases = [("size", 0), ("size", -1), ("size", True), ("size", 1.0),
                 ("sha256", "0" * 63), ("sha256", "0" * 65), ("sha256", "z" * 64),
                 ("sha256", "0" * 64 + "\n"), ("sha256", "A" * 64)]
        for field, value in cases:
            with self.subTest(field=field, value=repr(value)):
                self.document = json.loads(json.dumps(original))
                self.document["files"][0][field] = value
                with self.assertRaises(ValueError):
                    validate_manifest(self.reload().read_bytes())

    def test_valid_format_but_wrong_values_rejected_at_verify_stage(self):
        """格式合法但值不符：错误 SHA256/大小在磁盘核对阶段以“损坏或被修改”拒绝；
        白名单内文件缺失按 OSError 失败关闭（实现现状，不静默通过）。"""
        self.document["files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "损坏或被修改"):
            verify_manifest(self.reload(), root=self.root)
        self.document["files"][0]["sha256"] = hashlib.sha256(b"synthetic-not-an-executable").hexdigest()
        self.document["files"][0]["size"] += 1
        with self.assertRaisesRegex(ValueError, "损坏或被修改"):
            verify_manifest(self.reload(), root=self.root)
        self.document["files"][0]["size"] -= 1
        (self.root / self.document["files"][0]["path"]).unlink()
        with self.assertRaises(OSError):
            verify_manifest(self.reload(), root=self.root)

    def test_manifest_size_limit_checked_before_parsing(self):
        """清单超过 4 MiB 在解析前拒绝：超限且非法 JSON 的文件报“清单过大”而非 JSON 错误；
        恰好 4 MiB 的合法清单仍可读取（边界值正向对照，上限本身不变）。"""
        oversized = self.root / "oversized.json"
        oversized.write_bytes(b"[" * (4 * 1024 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "清单过大"):
            manifest_bytes(oversized)
        padded = self.root / "padded.json"
        padded.write_bytes(self.manifest.read_bytes()
                           + b" " * (4 * 1024 * 1024 - self.manifest.stat().st_size))
        self.assertEqual(len(manifest_bytes(padded)), 4 * 1024 * 1024)

    def test_verification_is_read_only_without_side_effects(self):
        """校验失败不产生副作用：不生成/修改 .sig，不改 EXE 字节，也不执行替身文件。"""
        signature = self.root / "manifest.json.sig"
        signature.write_bytes(b"not-a-signature")
        wrong_key = self.root / "wrong-public.pem"
        wrong_key.write_bytes(b"-----BEGIN PUBLIC KEY-----\nnot-a-real-key\n-----END PUBLIC KEY-----\n")
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())
        exe = self.root / self.document["files"][0]["path"]
        exe_bytes = exe.read_bytes()
        with self.assertRaisesRegex(ValueError, "签名校验失败"):
            verify_manifest(self.manifest, root=self.root, signature=signature, public_key=wrong_key)
        self.assertEqual(exe.read_bytes(), exe_bytes)
        self.assertEqual(signature.read_bytes(), b"not-a-signature")
        self.assertEqual(sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*")
                                if p.is_file()), before)

    def test_real_file_symlink_out_of_scope_is_rejected_or_skipped(self):
        """真实文件符号链接指向范围外时拒绝；系统不允许创建链接则如实跳过，不用 mock 冒充。"""
        outside = Path(self.temporary.name + "_outside")
        outside.mkdir()
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        entry_path = self.root / self.document["files"][0]["path"]
        target = outside / "outside.exe"
        target.write_bytes(entry_path.read_bytes())
        entry_path.unlink()
        try:
            entry_path.symlink_to(target)
        except OSError:
            self.skipTest("当前系统未开放符号链接创建，跳过真实链接验证")
        with self.assertRaisesRegex(ValueError, "范围外路径"):
            verify_manifest(self.manifest, root=self.root)

    def test_real_directory_junction_out_of_scope_is_rejected_or_skipped(self):
        """真实目录联接（junction）指向范围外时拒绝；创建失败则如实跳过。"""
        if sys.platform != "win32":
            self.skipTest("目录联接为 Windows 能力")
        outside = Path(self.temporary.name + "_junction_outside")
        outside.mkdir()
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        (outside / "CAN升级上位机_Local_v1.2.0.exe").write_bytes(b"synthetic-not-an-executable")
        dist = self.root / "Local/CanPython_Local/dist"
        real = dist.rename(self.root / "real_dist")
        self.addCleanup(shutil.rmtree, real, ignore_errors=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(dist), str(outside)],
                                capture_output=True, text=True, errors="ignore")
        if result.returncode != 0:
            self.skipTest("当前系统无法创建目录联接，跳过真实链接验证")
        with self.assertRaisesRegex(ValueError, "范围外路径"):
            verify_manifest(self.manifest, root=self.root)


if __name__ == "__main__":
    unittest.main()
