"""验证分层边界、Keil 配置及重构前核心算法，不能替代真机断电测试。"""
from pathlib import Path
import hashlib
import re
import unittest
import xml.etree.ElementTree as ET

from refactor_baseline import BASELINE, CONTEXT_FUNCTIONS, COMMAND_BRANCH_BASELINE

ROOT = Path(__file__).resolve().parents[2]


def function_body(text: str, name: str) -> str:
    """读取完整函数体，供测试层比较源码算法而非编译后的地址变化。"""
    clean = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    match = re.search(r'\b' + name + r'\s*\([^;{}]*\)\s*\{', clean)
    if match is None:
        raise AssertionError(f"找不到函数：{name}")
    start = match.end() - 1
    end, depth = start + 1, 1
    while depth:
        if clean[end] == '{': depth += 1
        if clean[end] == '}': depth -= 1
        end += 1
    return clean[start:end]


class FirmwareLayerTests(unittest.TestCase):
    def test_command_branches_match_pre_refactor(self):
        """分发器拆成十一种命令接口后，仍应执行原条件分支的全部语句。"""
        for path, name, expected in COMMAND_BRANCH_BASELINE:
            with self.subTest(command=name):
                content = function_body((ROOT / path).read_text(encoding='utf-8'), name)
                content = re.sub(r'\bctx->', '', content)
                for target in CONTEXT_FUNCTIONS:
                    content = re.sub(r'\b' + target + r'\(ctx,\s*', target + '(', content)
                    content = re.sub(r'\b' + target + r'\(ctx\)', target + '()', content)
                content = re.sub(r'uint8_t command = frame->data\[0\];', '', content)
                content = re.sub(r'uint8_t status;|uint16_t sequence;|uint8_t length;', '', content)
                content = content.replace('BootIndicatorsSelectUpdate();',
                    'boot_led_off_at = 0U; HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);')
                content = re.sub(r'\s+', '', content)
                self.assertEqual(hashlib.sha256(content.encode()).hexdigest(), expected)

    def test_app_reset_remains_after_activity_update(self):
        """保持请求写入/应答、LED 更新、到期复位的原有主循环顺序。"""
        path = ROOT / 'Can_App/Firmware/Runtime/app_runtime.c'
        content = function_body(path.read_text(encoding='utf-8'), 'AppRuntimeTick')
        self.assertLess(content.index('AppUpgradeTick'), content.index('AppIndicatorsTick'))
        self.assertLess(content.index('AppIndicatorsTick'), content.index('AppUpgradeResetIfDue'))

    def test_core_algorithm_bodies_match_pre_refactor(self):
        """忽略注释、排版和显式上下文参数，锁定重构前七十一个算法函数。"""
        for path, name, expected in BASELINE:
            with self.subTest(function=name, path=path):
                text = (ROOT / path).read_text(encoding='utf-8')
                content = function_body(text, name)
                for current, old in [('BootSha256Init', 'si'), ('BootSha256Update', 'su'),
                                     ('BootSha256Final', 'sf')]:
                    content = re.sub(r'\b' + current + r'\b', old, content)
                if name in CONTEXT_FUNCTIONS:
                    content = re.sub(r'\bctx->', '', content)
                    for target in CONTEXT_FUNCTIONS:
                        content = re.sub(r'\b' + target + r'\(ctx,\s*', target + '(', content)
                        content = re.sub(r'\b' + target + r'\(ctx\)', target + '()', content)
                content = re.sub(r'\s+', '', content)
                if name in ('BootBoardGpioInit', 'AppBoardGpioInit'):
                    # 板级有意改成三灯+PA4模拟输入，不能再锁定旧版驱动STATUS的摘要。
                    self.assertEqual(hashlib.sha256(content.encode()).hexdigest(),
                                     'a16f9f30204cc0a7ba186b2628b52b23e3129d3974495d7eac7ddcf50a2c890a')
                    continue
                if name == 'ReadDeviceInfoPart':
                    # 本次仅移除 Boot 自身版本；补回旧语句后，其余硬件及 App 查询必须一致。
                    self.assertNotIn('BOOT_VERSION_CODE', content)
                    content = content.replace(
                        'return0U;', 'if(part==5U)returnBOOT_VERSION_CODE;return0U;')
                if name == 'BootSwapRun':
                    # 本次仅加交换常亮提示；其余掉电恢复算法仍与旧摘要完全一致。
                    self.assertIn('BootIndicatorsSelectUpdate();', content)
                    content = content.replace('BootIndicatorsSelectUpdate();', '')
                self.assertEqual(hashlib.sha256(content.encode()).hexdigest(), expected)

    def test_custom_modules_fit_two_hundred_lines(self):
        """仅约束自定义 Firmware 层，不拆改原厂 HAL/CMSIS。"""
        for project in ('Can_Boot', 'Can_App'):
            for path in (ROOT / project / 'Firmware').rglob('*'):
                if path.suffix not in ('.c', '.h'):
                    continue
                with self.subTest(path=path):
                    self.assertLessEqual(len(path.read_text(encoding='utf-8').splitlines()), 200)

    def test_keil_compiles_every_module_exactly_once(self):
        """防止新增模块漏编译，以及遗留源文件造成重复符号。"""
        for project in ('Can_Boot', 'Can_App'):
            directory = ROOT / project / 'MDK-ARM'
            tree = ET.parse(directory / 'CAN.uvprojx')
            expected = {p.resolve() for p in (ROOT / project / 'Firmware').rglob('*.c')}
            for target in tree.findall('./Targets/Target'):
                listed = [(directory / n.text).resolve() for n in target.findall('./Groups/Group/Files/File/FilePath')
                          if n.text.endswith('.c')]
                self.assertEqual(len(listed), len(set(listed)))
                self.assertTrue(expected.issubset(listed))
                self.assertTrue(all(p.exists() for p in listed))

    def test_both_led_targets_link_to_primary(self):
        """两个演示版本只改变 LED7 模式，不产生旧 A/B 链接地址。"""
        tree = ET.parse(ROOT / 'Can_App/MDK-ARM/CAN.uvprojx')
        targets = tree.findall('./Targets/Target')
        self.assertEqual({n.findtext('TargetName') for n in targets},
                         {'CAN_App_Primary', 'CAN_App_Primary_Blink'})
        for target in targets:
            memory = target.find('./TargetOption/TargetArmAds/ArmAdsMisc/OnChipMemories/OCR_RVCT4')
            self.assertEqual(int(memory.findtext('StartAddress'), 16), 0x08008000)
            self.assertEqual(int(memory.findtext('Size'), 16), 0xB000)
            defines = target.findtext('./TargetOption/TargetArmAds/Cads/VariousControls/Define')
            if target.findtext('TargetName').endswith('_Blink'):
                self.assertIn('APP_LED7_MODE=1', defines)
            else:
                self.assertNotIn('APP_LED7_MODE=1', defines)

    def test_all_custom_functions_have_chinese_relationship_comments(self):
        """函数说明应包含意义和真实上下层调用入口，不能只写通用模板。"""
        for project in ('Can_Boot', 'Can_App'):
            for path in (ROOT / project / 'Firmware').rglob('*.c'):
                text = path.read_text(encoding='utf-8')
                for match in re.finditer(r'^(?:static\s+)?(?:uint\d+_t|void|int)\s+\w+\([^;{}]*\)\s*\{', text, re.M):
                    before = text[:match.start()]
                    comment = re.search(r'/\* 功能：[^*]*(?:\*(?!/)[^*]*)*\*/\s*$', before, re.S)
                    self.assertIsNotNone(comment, str(path))
                    self.assertIn('上层：', comment[0])
                    self.assertIn('下层：', comment[0])


if __name__ == '__main__':
    unittest.main()
