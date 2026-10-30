"""板级安全与诊断层边界检查；不能替代万用表和真实外设测试。"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ModuleSafetyTests(unittest.TestCase):
    def test_no_pa4_output_or_legacy_led_module(self):
        """Boot/App均只能把PA4配置为模拟高阻，源代码中不得再写PA4电平。"""
        for project in ("Can_App", "Can_Boot"):
            for file in (ROOT / project / "Firmware").rglob("*.c"):
                text = file.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"HAL_GPIO_(?:Write|Toggle)Pin\(GPIOA,\s*GPIO_PIN_4")
            board = (ROOT/project/"Firmware/Board"/(
                "app_board.c" if project == "Can_App" else "boot_board.c")).read_text(encoding="utf-8")
            self.assertIn("gpio.Pin = GPIO_PIN_4;\n    gpio.Mode = GPIO_MODE_ANALOG;", board)
        self.assertFalse((ROOT/"Can_App/Firmware/Indicators/app_led14.c").exists())

    def test_gnss_not_driven_when_only_stlink_powered(self):
        """USART3不启用发射，PA7开漏释放；不能主动给未供电定位模块输出高电平。"""
        serial = (ROOT/"Can_App/Firmware/Board/app_serial.c").read_text(encoding="utf-8")
        cr1 = re.search(r"USART3->CR1 = USART_CR1_UE[^;]*;", serial)[0]
        self.assertNotIn("USART_CR1_TE", cr1)
        gnss = (ROOT/"Can_App/Firmware/Drivers/Lc76g/lc76g.c").read_text(encoding="utf-8")
        self.assertIn("GPIO_MODE_OUTPUT_OD", gnss)

    def test_no_heavy_float_or_scanf_in_protocol_parsers(self):
        """避免串口解析拉入大型格式化/浮点库，给后续App扩展保留空间。"""
        for folder in ("Ec200u", "Lc76g"):
            for path in (ROOT/"Can_App/Firmware/Drivers"/folder).glob("*.c"):
                text = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
                self.assertNotRegex(text, r"\b(?:sscanf|strtod|atof|printf|double|float)\b")

    def test_diagnostic_is_deferred_and_silent(self):
        """CAN ISR只登记请求；SPI写验与快照生成不能在中断里执行。"""
        receive = (ROOT/"Can_App/Firmware/Communication/app_receive.c").read_text(encoding="utf-8")
        self.assertIn("AppDiagnosticsRequest", receive)
        self.assertNotIn("PersistenceTest(", receive)
        self.assertNotIn("AppDiagnosticValue(", receive)
        response = (ROOT/"Can_App/Firmware/Communication/app_diagnostics.c").read_text(encoding="utf-8")
        self.assertIn("AppQueueTx(&header, data, 0U)", response)
        self.assertIn("APP_CMD_DIAGNOSTIC_ACTION", receive)

    def test_eeprom_guard_and_reserved_region(self):
        """保留区测试必须明确动作和魔数，普通诊断字段不得写EEPROM。"""
        config = (ROOT/"Can_App/Firmware/Contracts/app_module_config.h").read_text(encoding="utf-8")
        self.assertIn("0xFF80U", config)
        response = (ROOT/"Can_App/Firmware/Communication/app_diagnostics.c").read_text(encoding="utf-8")
        self.assertIn("field != 1U || guard != 0xA5U", response)
        persistence = (ROOT/"Can_App/Firmware/Services/Persistence/persistence.c").read_text(encoding="utf-8")
        self.assertIn("APP_EEPROM_TEST_ADDRESS", persistence)
        self.assertIn("memcmp(data, out, length) == 0", persistence)
        self.assertIn("test_data[i] = (uint8_t)~test_data[i]", persistence)


if __name__ == "__main__":
    unittest.main()
