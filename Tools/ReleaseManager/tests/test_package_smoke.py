"""发行自检门禁负向回归：假EXE/假进程，不运行来源不明的二进制。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import package_smoke as smoke
from Tools.ReleaseManager import smoke_process as processes
from Tools.ReleaseManager import cli


class PackageSmokeTests(unittest.TestCase):
    def setUp(self):
        """路径指向临时发行根，模拟成功标识，不使用真实EXE或账号。"""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        root = patch.object(smoke, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        self.version = "9.1.0"
        self.exe = smoke.expected_executable("local", self.version)
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"synthetic-PE-never-execute")

    def success(self, executable, argument, environment):
        """返回与实际入口相同的机器标识，记录隔离环境供断言。"""
        self.environment = environment
        output = self.version if argument == "--version" else (
            f"{smoke.CHECK_MARKER}:local:{self.version}")
        return {"argument": argument, "exit_code": 0, "output": output}

    def test_positive_report_binds_hash_version_and_isolated_environment(self):
        """成功报告绑定实际文件，清理Qt/解释器注入项，数据目录是临时的。"""
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": "untrusted",
                                    "QT_PLUGIN_PATH": "untrusted", "_PYI_FAKE": "untrusted"}), \
                patch.object(smoke, "_run", side_effect=self.success):
            result = smoke.smoke_product("local", self.exe, self.version)
        self.assertEqual(result["sha256"], smoke.file_hash(self.exe))
        self.assertEqual(len(result["checks"]), 2)
        self.assertNotIn("QT_QPA_PLATFORM", self.environment)
        self.assertNotIn("PYTHONPATH", self.environment)
        self.assertNotIn("QT_PLUGIN_PATH", self.environment)
        self.assertNotIn("_PYI_FAKE", self.environment)
        self.assertFalse(Path(self.environment["CAN_UPGRADE_DATA_DIR"]).exists())
        report = self.root / "build" / f"smoke-local_v{self.version}.json"
        self.assertEqual(json.loads(report.read_text(encoding="utf-8")), result)

    def test_zero_exit_without_matching_marker_or_version_is_rejected(self):
        """仅退出0、其他产品或其他版本的标识均不能冒充成功。"""
        for bad in ("", "OK", f"{smoke.CHECK_MARKER}:cloud:{self.version}",
                    f"{smoke.CHECK_MARKER}:local:0.0.0"):
            def result(executable, argument, environment):
                """版本正确但安全自检标识不正确。"""
                return {"argument": argument, "exit_code": 0,
                        "output": self.version if argument == "--version" else bad}
            with self.subTest(marker=bad), patch.object(smoke, "_run", side_effect=result):
                with self.assertRaisesRegex(ValueError, "标识"):
                    smoke.smoke_product("local", self.exe, self.version)
        with patch.object(smoke, "_run", return_value={"output": "0.0.0"}):
            with self.assertRaisesRegex(ValueError, "运行版本"):
                smoke.smoke_product("local", self.exe, self.version)

    def test_unknown_path_and_changed_executable_are_rejected(self):
        """固定路径以外的文件不执行；执行期间被更换的产物也不发布。"""
        with patch.object(smoke, "_run") as run:
            with self.assertRaisesRegex(ValueError, "路径"):
                smoke.smoke_product("local", self.root / "external.exe", self.version)
            run.assert_not_called()
        def tamper(executable, argument, environment):
            """模拟并发修改，正常成功输出不能掩盖产物变化。"""
            executable.write_bytes(b"changed")
            return self.success(executable, argument, environment)
        with patch.object(smoke, "_run", side_effect=tamper):
            with self.assertRaisesRegex(ValueError, "发生变化"):
                smoke.smoke_product("local", self.exe, self.version)

    def test_process_failure_timeout_and_excess_output_fail_closed(self):
        """仅模拟进程生命周期；超时/崩溃/异常大输出均不被当作通过。"""
        for mode in ("failure", "timeout", "long"):
            process = Mock(pid=987654321)
            process.returncode = 5 if mode == "failure" else 0
            process.communicate.return_value = (b"x"*16385 if mode == "long" else b"test", b"diagnostic")
            if mode == "timeout":
                process.communicate.side_effect = [subprocess.TimeoutExpired("selfcheck", 60), (b"partial", b"diagnostic")]
                process.poll.return_value = 0
            def spawn(*args, **kwargs):
                """把输出写入测试日志句柄，不启动任何系统进程。"""
                self.assertEqual(kwargs["stdout"], subprocess.PIPE)
                self.assertEqual(kwargs["stderr"], subprocess.PIPE)
                return process
            with self.subTest(mode=mode), patch.object(processes.subprocess, "Popen", side_effect=spawn):
                with self.assertRaises(ValueError):
                    smoke._run(self.exe, "--version", {"SystemRoot": "C:/Windows"})

    def test_finalize_refuses_missing_products_and_never_tags_on_failure(self):
        """缺产品直接拒绝；自检失败时清单/正式标签都不能创建。"""
        with self.assertRaisesRegex(ValueError, "三款"):
            smoke.validate_release_products([self.exe], self.version)
        with patch.object(cli, "require_release_source"), patch.object(
                cli, "validate_release_products", side_effect=ValueError("test")), \
                patch.object(cli, "tag_release") as tag, patch.object(cli, "write_manifest") as manifest:
            with self.assertRaises(ValueError):
                cli.finalize_release([], self.version, "test-sha")
            tag.assert_not_called()
            manifest.assert_not_called()

    def test_successful_finalize_order_and_source_drift(self):
        """最终复验之后才能写清单和标签；途中源码变化则停止。"""
        events = []
        with patch.object(cli, "require_release_source", side_effect=lambda *a: events.append("source")), \
                patch.object(cli, "validate_release_products", side_effect=lambda *a: events.append("exe") or []), \
                patch.object(cli, "write_manifest", side_effect=lambda *a: events.append("manifest")), \
                patch.object(cli, "tag_release", side_effect=lambda *a: events.append("tag")):
            cli.finalize_release([], self.version, "sha")
        self.assertEqual(events, ["source", "exe", "source", "manifest", "manifest", "source", "tag"])
        with patch.object(cli, "require_release_source", side_effect=["sha", ValueError("drift")]), \
                patch.object(cli, "validate_release_products"), patch.object(cli, "tag_release") as tag:
            with self.assertRaises(ValueError):
                cli.finalize_release([], self.version, "sha")
            tag.assert_not_called()

    def test_second_manifest_write_failure_does_not_leave_release_tag(self):
        """最终带标签名的清单也先落盘，写失败不能留下正式Git标签。"""
        with patch.object(cli, "require_release_source"), patch.object(
                cli, "validate_release_products"), patch.object(
                cli, "write_manifest", side_effect=[{}, OSError("disk full")]), patch.object(
                cli, "tag_release") as tag:
            with self.assertRaises(OSError):
                cli.finalize_release([], self.version, "sha")
            tag.assert_not_called()

    def test_timeout_only_targets_the_spawned_process_tree(self):
        """校验超时清理的精确PID，不执行真实taskkill，不影响用户其他软件。"""
        if os.name != "nt":
            self.skipTest("Windows进程树清理断言")
        process = Mock(pid=987654321)
        process.returncode = -1
        process.communicate.side_effect = [subprocess.TimeoutExpired("selfcheck", 60), (b"partial", b"diagnostic")]
        process.poll.return_value = None
        with patch.object(processes.subprocess, "Popen", return_value=process), patch.object(
                processes.subprocess, "run") as terminate:
            with self.assertRaisesRegex(ValueError, "超时"):
                smoke._run(self.exe, "--version", {"SystemRoot": "C:/Windows"})
            command = terminate.call_args.args[0]
            self.assertEqual(command[1:], ["/PID", "987654321", "/T", "/F"])
            process.kill.assert_called_once()

    def test_stderr_is_separate_and_cannot_spoof_stdout_success(self):
        """诊断文字不污染版本；stderr里的成功标识也不能伪装stdout成功。"""
        process = Mock(returncode=0)
        process.communicate.return_value = (b"9.1.0\r\n", b"diagnostic warning\r\n")
        with patch.object(processes.subprocess, "Popen", return_value=process):
            result = smoke._run(self.exe, "--version", {"SystemRoot": "C:/Windows"})
        self.assertEqual(result["output"], self.version)
        self.assertEqual(result["stderr"], "diagnostic warning")
        def fake(executable, argument, environment):
            """仅把成功标识放到stderr，必须被拒绝。"""
            return {"argument": argument, "exit_code": 0,
                    "output": self.version if argument == "--version" else "",
                    "stderr": f"{smoke.CHECK_MARKER}:local:{self.version}"}
        with patch.object(smoke, "_run", side_effect=fake):
            with self.assertRaisesRegex(ValueError, "标识"):
                smoke.smoke_product("local", self.exe, self.version)

    def test_failure_report_keeps_raw_results_and_does_not_retry(self):
        """即使版本查询失败也落下诊断，只执行一次，不重试碰运气。"""
        bad = {"argument": "--version", "exit_code": 0, "output": "unexpected",
               "stderr": "diagnostic", "timed_out": False}
        with patch.object(smoke, "_run", return_value=bad) as run:
            with self.assertRaisesRegex(ValueError, "诊断记录"):
                smoke.smoke_product("local", self.exe, self.version)
            self.assertEqual(run.call_count, 1)
        report = json.loads((self.root/"build"/f"smoke-local_v{self.version}.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"], [bad])
