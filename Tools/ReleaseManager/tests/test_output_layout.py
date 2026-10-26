"""发布输出布局回归：使用临时目录和模拟构建，不重打包或移动已发布 EXE。"""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import builder, cli
from Tools.ReleaseManager.config import available_executable


class OutputLayoutTests(unittest.TestCase):
    """平铺输出与旧版本保护必须同时成立，不能以整理目录为由覆盖发布记录。"""

    def test_flat_path_without_creating_folders(self):
        """路径检查只计算 dist 下的带版本 EXE，不预建版本目录。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            result = available_executable(root, "Local", "1.2.3")
            self.assertEqual(result, root / "dist/Local_v1.2.3.exe")
            self.assertEqual(list(root.iterdir()), [])

    def test_existing_flat_and_legacy_exe_are_protected(self):
        """平铺文件和旧版本子目录中相同版本的 EXE 都拒绝覆盖。"""
        for relative in ("dist/Local_v1.2.3.exe", "dist/v1.2.3/Local_v1.2.3.exe"):
            with self.subTest(path=relative), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                old = root / relative
                old.parent.mkdir(parents=True)
                old.write_bytes(b"published")
                with self.assertRaises(FileExistsError):
                    available_executable(root, "Local", "1.2.3")
                self.assertEqual(old.read_bytes(), b"published")

    def test_build_passes_dist_root_to_pyinstaller(self):
        """构建命令使用 dist 根目录；不依赖真实 PyInstaller 或真实 EXE。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "client"
            project.mkdir()
            executable = project / "dist/Local_v1.2.3.exe"

            def build(command, **kwargs):
                """模拟构建产物并检查 CLI 参数，所有文件仅落在临时目录。"""
                self.assertEqual(command[command.index("--distpath") + 1],
                                 str(project / "dist"))
                self.assertEqual(kwargs["cwd"], project)
                executable.parent.mkdir()
                executable.write_bytes(b"synthetic exe")

            with patch.object(builder, "ROOT", root), patch.object(
                    builder, "PROJECTS", {"local": ("client", "Local", "test.spec")}), \
                    patch.object(builder, "assert_consistent", return_value="1.2.3"), \
                    patch.object(builder.shutil, "which", return_value="git"), \
                    patch.object(builder, "compile_product", return_value=None), \
                    patch.object(builder.subprocess, "run", side_effect=build) as run, \
                    patch.object(builder, "verify_exe") as verify, \
                    patch.object(builder, "smoke_product") as smoke:
                self.assertEqual(builder.build_product("local"), executable)
                verify.assert_called_once_with(executable, "1.2.3")
                smoke.assert_called_once_with("local", executable, "1.2.3")
                with self.assertRaises(FileExistsError):
                    builder.build_product("local")
                self.assertEqual(run.call_count, 1)
            self.assertEqual(list(executable.parent.iterdir()), [executable])

    def test_prepare_checks_flat_output_before_version_changes(self):
        """prepare 发现目标 EXE 已存在时，拒绝升级版本，也不修改日志。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            version = root / "VERSION"
            version.write_text("1.2.2\n", encoding="utf-8")
            target = root / "client/dist/Local_v1.2.3.exe"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"published")
            with patch.object(cli, "ROOT", root), patch.object(
                    cli, "PROJECTS", {"local": ("client", "Local", "test.spec")}), \
                    patch.object(cli, "assert_consistent", return_value="1.2.2"), \
                    patch.object(cli, "ensure_new_tag"), patch.object(cli, "runtime_paths") as paths:
                with self.assertRaises(FileExistsError):
                    cli.prepare("patch", "test")
                paths.assert_not_called()
            self.assertEqual(version.read_text(encoding="utf-8"), "1.2.2\n")

    def test_release_checks_flat_output_before_tests_and_commit(self):
        """正式 release 同样在回归、提交、打包前拦截重复版本。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "client/dist/Local_v1.2.3.exe"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"published")
            with patch.object(cli, "ROOT", root), patch.object(
                    cli, "PROJECTS", {"local": ("client", "Local", "test.spec")}), \
                    patch.object(cli, "assert_consistent", return_value="1.2.3"), \
                    patch.object(cli, "ensure_new_tag"), patch.object(cli, "test_all") as tests, \
                    patch.object(sys, "argv", ["release", "release", "--message", "test"]):
                with self.assertRaises(FileExistsError):
                    cli.main()
                tests.assert_not_called()

    def test_manifests_stay_outside_dist_and_keep_versions(self):
        """校验清单在根 build 按版本留存，不向客户端 dist 添加文件或目录。"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            exe = root / "client/dist/Local_v1.2.3.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"synthetic exe")
            with patch.object(builder, "ROOT", root):
                builder.write_manifest([exe], "1.2.3", "first", True)
                first = root / "build/release-manifest_v1.2.3.json"
                original = first.read_bytes()
                builder.write_manifest([exe], "1.2.4", "second", False)
            self.assertEqual(first.read_bytes(), original)
            self.assertEqual(json.loads(original)["git_tag"], "v1.2.3")
            self.assertTrue((root / "build/release-manifest_v1.2.4.json").is_file())
            self.assertEqual(list(exe.parent.iterdir()), [exe])


if __name__ == "__main__":
    unittest.main()
