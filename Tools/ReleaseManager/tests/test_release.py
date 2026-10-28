"""版本规则、秘密排除、PE 资源及 Git 暂存隔离回归；均不操作真实设备。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import json
import os
import shutil
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import git_release, build_metadata
from Tools.ReleaseManager import builder
from Tools.ReleaseManager import cli
from Tools.ReleaseManager.config import RELEASE_AUTHOR
from Tools.ReleaseManager.source_scope import allowed, source_files
from Tools.ReleaseManager.versioning import bumped, parse_version, assert_consistent


class ReleaseTests(unittest.TestCase):
    """统一发布边界测试，临时 Git 仓库与当前真实仓库完全隔离。"""

    def test_bumps(self):
        """三种修改正确加位并清零低位，支持多位整数。"""
        self.assertEqual(bumped("1.0.0", "patch"), "1.0.1")
        self.assertEqual(bumped("1.2.9", "minor"), "1.3.0")
        self.assertEqual(bumped("1.2.9", "major"), "2.0.0")
        self.assertEqual(bumped("20.20.20", "patch"), "20.20.21")

    def test_invalid(self):
        """Windows 版本限制及非法格式在构建之前拒绝。"""
        for value in ("1.0", "01.0.0", "1.-1.0", "65536.0.0", "1.0.0-beta"):
            with self.assertRaises(ValueError):
                parse_version(value)

    def test_runtime_sync(self):
        """两款客户端内置元数据必须与中央 VERSION 一致。"""
        self.assertEqual(len(parse_version(assert_consistent())), 3)

    def test_scope(self):
        """私钥、账号授权、数据库、缓存不得混入源码提交。"""
        prefix = "Local/CanPython_Local/"
        for suffix in ("dist/a.exe", "app/private_key.pem", "a.db", "offline.canlic",
                       "app/.env", "admin-only/a.py", "123_register.canauth.json"):
            self.assertFalse(allowed(prefix + suffix), suffix)
        self.assertTrue(allowed(prefix + "app/storage/audit_admin_public.pem"))
        self.assertTrue(allowed("Local/LocalAuthAdmin/admin_tool/issuer.py"))
        self.assertTrue(allowed("Local/LocalAuthAdmin/issuance_store.py"))
        self.assertFalse(allowed("Local/LocalAuthAdmin/keys/admin_private_key.pem"))
        self.assertFalse(allowed("Local/LocalAuthAdmin/data/issued_authorizations.db"))
        self.assertFalse(allowed("Cloud/CloudServer/app/main.py"))
        self.assertFalse(allowed("Can_App/Core/Inc/app_version.h"))
        self.assertGreater(len(source_files()), 100)

    def test_version_resource(self):
        """生成的 PE 版本资源可由 PyInstaller 正确解析。"""
        from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file
        with tempfile.TemporaryDirectory() as folder:
            name, resource = build_metadata.spec_metadata("viewer", folder)
            self.assertIn(assert_consistent(), name)
            info = load_version_info_from_text_file(resource)
            major, minor, patch_number = parse_version(assert_consistent())
            self.assertEqual(info.ffi.fileVersionMS, (major << 16) | minor)
            self.assertEqual(info.ffi.fileVersionLS, patch_number << 16)
            strings = Path(resource).read_text(encoding="utf-8")
            self.assertIn(f"'Author', '{RELEASE_AUTHOR}'", strings)
            self.assertIn(f"'CompanyName', '{RELEASE_AUTHOR}'", strings)

    def test_regression_gate_includes_integrated_signer(self):
        """统一管理员工具的签发逻辑不能被正式发布回归遗漏。"""
        with patch.object(cli.subprocess, "run") as run:
            cli.test_all()
        directories = [call.kwargs["cwd"].relative_to(cli.ROOT).as_posix() for call in run.call_args_list]
        self.assertIn("Local/LocalAuthAdmin", directories)

    def test_isolated_build_git(self):
        """DLL 隔离环境清空 PATH 后仍以传入的 Git 绝对路径读取提交号。"""
        binary = shutil.which("git")
        self.assertIsNotNone(binary)
        with tempfile.TemporaryDirectory() as folder, patch.dict(
                os.environ, {"PATH": "", "CAN_RELEASE_GIT": binary}):
            name, resource = build_metadata.spec_metadata("local", folder)
            self.assertTrue(Path(resource).is_file())

    def test_scoped_git_commit(self):
        """真实执行 commit --only 后，原有暂存文档及其未暂存变化均保留。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def run(*args):
                return subprocess.check_output(["git", *args], cwd=root)
            run("init", "-q")
            run("config", "user.email", "test@example.invalid")
            run("config", "user.name", "Release Test")
            (root / "VERSION").write_text("0.0.0")
            (root / "manual.docx").write_bytes(b"original")
            run("add", ".")
            run("commit", "-qm", "initial")
            (root / "manual.docx").write_bytes(b"staged")
            run("add", "manual.docx")
            (root / "manual.docx").write_bytes(b"unstaged")
            (root / "VERSION").write_text("1.0.0")
            (root / "AGENTS.md").write_text("rules")
            with patch.object(git_release, "ROOT", root), patch.object(
                    git_release, "source_files", return_value=["VERSION", "AGENTS.md"]):
                sha = git_release.commit_sources("1.0.0", "基线")
                git_release.tag_release("1.0.0", sha)
                with self.assertRaises(ValueError):
                    git_release.ensure_new_tag("1.0.0")
            self.assertEqual(run("show", "HEAD:manual.docx"), b"original")
            self.assertEqual(run("show", ":manual.docx"), b"staged")
            self.assertEqual((root / "manual.docx").read_bytes(), b"unstaged")
            self.assertEqual(run("rev-parse", "v1.0.0^{}").decode().strip(), sha)
            self.assertEqual(run("show", "-s", "--format=%an|%cn", "HEAD").decode().strip(),
                             f"{RELEASE_AUTHOR}|{RELEASE_AUTHOR}")
            self.assertEqual(run("for-each-ref", "--format=%(taggername)",
                                 "refs/tags/v1.0.0").decode().strip(), RELEASE_AUTHOR)

    def test_archive_paths(self):
        """Windows 与其他平台的 TOC 路径分隔符均可定位运行版本元数据。"""
        version = assert_consistent()
        fields = {b"FileVersion": version.encode(), b"ProductVersion": version.encode(),
                  b"Comments": b"Git abc", b"Author": RELEASE_AUTHOR.encode(),
                  b"CompanyName": RELEASE_AUTHOR.encode()}
        pe = SimpleNamespace(FileInfo=[[SimpleNamespace(StringTable=[
            SimpleNamespace(entries=fields)])]], close=lambda: None)
        for separator in ("/", "\\"):
            name = separator.join(("app", "software_release.json"))
            def extract(requested):
                self.assertEqual(requested, name)
                return json.dumps({"version": version}).encode()
            archive = SimpleNamespace(toc={name: None}, extract=extract)
            with patch("pefile.PE", return_value=pe), patch(
                    "PyInstaller.archive.readers.CArchiveReader", return_value=archive), patch.object(
                    builder, "commit_id", return_value="abc"), patch.object(
                    builder, "verify_native_archive"):
                builder.verify_exe(Path(f"CAN升级上位机_Local_v{version}.exe"), version)

    def test_manifest_beijing_without_tzdata(self):
        """没有第三方时区库也能生成北京时间及 EXE 校验清单。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            exe = root / "test.exe"
            exe.write_bytes(b"synthetic build")
            with patch.object(builder, "ROOT", root):
                data = builder.write_manifest([exe], "1.0.0", "abc", False)
            self.assertTrue(data["built_at_beijing"].endswith("+08:00"))
            self.assertEqual(data["author"], RELEASE_AUTHOR)
            self.assertIsNone(data["git_tag"])
            self.assertEqual(json.loads((root / "build/release-manifest_v1.0.0.json").read_text(
                encoding="utf-8"))["git_commit"], "abc")

    def test_manifest_failure_does_not_tag(self):
        """清单写入异常时，不创建正式发布标签。"""
        with patch.object(cli, "write_manifest", side_effect=OSError("test")), patch.object(
                cli, "tag_release") as tag, patch.object(
                cli, "require_release_source"), patch.object(cli, "validate_release_products"):
            with self.assertRaises(OSError):
                cli.finalize_release([], "1.0.0", "abc")
            tag.assert_not_called()


if __name__ == "__main__":
    unittest.main()
