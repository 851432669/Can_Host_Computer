"""开发回归检查：验证纯 C 手动版本配置；不参与 App 编译或版本生成。"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
HEADER = ROOT / "Can_App/Core/Inc/app_version_config.h"
FIELDS = ("APP_MODEL_ID", "APP_VERSION_MAJOR", "APP_VERSION_MINOR")


class AppVersionConfigTests(unittest.TestCase):
    def test_only_manual_c_configuration_remains(self):
        """App 的唯一版本来源为 C 头文件，不存在 JSON 配置或 Python 生成入口。"""
        content = HEADER.read_text(encoding="utf-8")
        for name in FIELDS:
            self.assertRegex(content, rf"(?m)^#define\s+{name}\s+\d+\s*$")
        self.assertIn("APP_VERSION_STRINGIFY(APP_MODEL_ID)", content)
        self.assertIn("1000000ULL", content)
        self.assertFalse((ROOT / "Can_App/app_versions.json").exists())
        self.assertFalse((ROOT / "Can_App/tools/app_version.py").exists())
        # 本测试只约束两个固件目录的版本入口；根目录历史工具不属固件构建依赖。
        for relative in ("Core/Inc/app_version.h", "Firmware/Contracts/app_types.h"):
            text = (ROOT / "Can_App" / relative).read_text(encoding="utf-8")
            self.assertIn('#include "app_version_config.h"', text)

    def test_c_compiler_checks_multiple_digits_and_overflow(self):
        """只在内存中替换测试值，用 C 编译器验证公式和边界，不改实际工程配置。"""
        compiler = os.environ.get("CAN_TEST_ARMCLANG") or shutil.which("armclang")
        if not compiler:
            self.skipTest("未指定 CAN_TEST_ARMCLANG；C 范围检查可由 Keil 构建验证")
        original = HEADER.read_text(encoding="utf-8")
        cases = (
            ((1, 0, 0), 1000000),
            ((20, 20, 20), 20020020),
            ((4294, 967, 295), 4294967295),
            ((1, 1000, 0), None),
            ((1, 0, 1000), None),
            ((4294, 967, 296), None),
            ((0, 0, 0), None),
        )
        for values, expected in cases:
            with self.subTest(values=values):
                source = original
                for name, value in zip(FIELDS, values):
                    source = re.sub(rf"(?m)(^#define\s+{name}\s+)\d+",
                                    lambda match: match[1] + str(value), source)
                if expected is not None:
                    source += f'\n_Static_assert(APP_VERSION_CODE == {expected}U, "version code");\n'
                    text_size = len("_".join(map(str, values))) + 1
                    source += f'_Static_assert(sizeof(APP_VERSION_TEXT) == {text_size}, "version text");\n'
                result = subprocess.run(
                    [compiler, "--target=arm-arm-none-eabi", "-mcpu=cortex-m3",
                     "-std=c11", "-fsyntax-only", "-x", "c", "-"],
                    input=source, capture_output=True, text=True, timeout=20)
                if expected is None:
                    self.assertNotEqual(result.returncode, 0, "非法版本必须被 C 编译检查拒绝")
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_keil_no_longer_generates_or_maintains_boot_version(self):
        """所有 Target 不执行版本生成命令，Boot 不维护自己的版本入口。"""
        for project in ("Can_Boot", "Can_App"):
            tree = ET.parse(ROOT / project / "MDK-ARM/CAN.uvprojx")
            for target in tree.findall("./Targets/Target"):
                self.assertEqual(target.findtext("./TargetOption/TargetCommonOption/BeforeMake/RunUserProg1"), "0")
                self.assertFalse(target.findtext("./TargetOption/TargetCommonOption/BeforeMake/UserProg1Name"))
        self.assertFalse((ROOT / "Can_Boot/Core/Inc/boot_version_generated.h").exists())
        self.assertFalse((ROOT / "Can_App/Core/Inc/app_version_generated.h").exists())
        config = (ROOT / "Can_Boot/Core/Inc/boot_config.h").read_text(encoding="utf-8")
        self.assertNotIn("boot_version_generated", config)


if __name__ == "__main__":
    unittest.main()
