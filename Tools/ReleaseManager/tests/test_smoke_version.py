"""实际诊断噪声回归：只解析唯一版本字段，不把其他输出误当版本，也不删除诊断。"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Tools.ReleaseManager import package_smoke as smoke


class SmokeVersionTests(unittest.TestCase):
    def test_captured_diagnostic_noise_does_not_replace_version_field(self):
        """重现第二次失败的输出形状；正确版本行与反汇编诊断共存仍明确可判。"""
        output = ("1.3.0\r\n[0x12345678] ANOMALY: meaningless REX prefix used\r\n"
                  "[0x12340000] ANOMALY: use of REX.w is meaningless (default operand size is 64)")
        self.assertEqual(smoke._version_value(output, "1.3.0"), "1.3.0")

    def test_missing_duplicate_conflicting_and_noncanonical_fields_rejected(self):
        """有且仅有一个精确ASCII版本行，不能用子串、第二个版本或重复输出混淆。"""
        for output in (None, "", "version:1.3.0", "v1.3.0", "1.3.0 extra",
                       "1.3.0\n1.3.0", "1.2.1\n1.3.0", "01.3.0",
                       "1.3.1\ndiagnostic", "1.٣.0", "1.3.0\n1.3.1"):
            with self.subTest(output=output), self.assertRaisesRegex(ValueError, "版本字段"):
                smoke._version_value(output, "1.3.0")

    def test_full_gate_keeps_raw_noise_and_binds_parsed_value(self):
        """完整门禁保留原始输出和解析值；成功标识仍精确匹配产品及版本。"""
        with tempfile.TemporaryDirectory() as folder, patch.object(smoke, "ROOT", Path(folder)):
            exe = smoke.expected_executable("local", "1.3.0")
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"synthetic-PE-never-execute")
            noise = "1.3.0\n[0x12345678] ANOMALY: meaningless REX prefix used"
            def result(executable, argument, environment):
                """不执行合成文件，给出带诊断的版本和精确自检标识。"""
                return {"argument": argument, "exit_code": 0, "stderr": "",
                        "output": noise if argument == "--version" else "CAN_SECURITY_SELF_CHECK_V1:local:1.3.0"}
            with patch.object(smoke, "_run", side_effect=result) as run:
                report = smoke.smoke_product("local", exe, "1.3.0")
            self.assertEqual(run.call_count, 2)
            self.assertEqual(report["checks"][0]["output"], noise)
            self.assertEqual(report["checks"][0]["version_value"], "1.3.0")
            self.assertEqual(report["status"], "passed")
