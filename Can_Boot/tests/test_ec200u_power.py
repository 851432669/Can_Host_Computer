"""编译并执行真实C电源状态机；验证模块掉电、限频和时钟回绕，不代替真机电气验证。"""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
KEY, RESET, BLOCK, RESTART, INVALIDATE = 1, 2, 4, 8, 16


class Ec200uPowerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """测试层把无HAL依赖的C模块编译为宿主动态库，避免仅测试Python重写模型。"""
        compiler = shutil.which("clang")
        if not compiler and os.name == "nt":
            candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files"))/"LLVM/bin/clang.exe"
            compiler = str(candidate) if candidate.exists() else None
        if not compiler:
            raise unittest.SkipTest("执行C状态机测试需要安装LLVM clang")
        cls.temp = tempfile.TemporaryDirectory(prefix="ec200u-power-")
        output = Path(cls.temp.name)/("power.dll" if os.name == "nt" else "power.so")
        driver = ROOT/"Can_App/Firmware/Drivers/Ec200u"
        args = [compiler, "-shared", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror",
                "-I", str(ROOT/"Can_App/Firmware/Contracts"), str(driver/"ec200u_power.c"),
                "-o", str(output)]
        if os.name == "nt":
            args += ["--target=x86_64-pc-windows-msvc", "-fuse-ld=lld", "-nostdlib",
                     "-Wl,/noentry,/export:Ec200uPowerStart,/export:Ec200uPowerTick"]
        else:
            args += ["-fPIC"]
        try:
            subprocess.run(args, check=True, capture_output=True, text=True)
            cls.lib = ctypes.CDLL(str(output))
            cls.lib.Ec200uPowerStart.argtypes = [ctypes.c_uint32]
            cls.lib.Ec200uPowerStart.restype = None
            cls.lib.Ec200uPowerTick.argtypes = [ctypes.c_uint32, ctypes.c_uint32,
                                               ctypes.c_uint8, ctypes.c_uint8]
            cls.lib.Ec200uPowerTick.restype = ctypes.c_uint8
        except Exception:
            cls.temp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        """释放Windows动态库句柄，保证测试临时文件可清理。"""
        if os.name == "nt":
            import _ctypes
            _ctypes.FreeLibrary(cls.lib._handle)
        cls.temp.cleanup()

    def setUp(self):
        """每个场景都从独立的MCU启动状态开始。"""
        self.lib.Ec200uPowerStart(0)

    def tick(self, now, level=1, responsive=False, failures=2):
        """用主循环时间、STATUS和AT结果驱动真实C函数。"""
        return self.lib.Ec200uPowerTick(now, level, responsive, failures)

    def test_cold_start_debounce_pulse_and_wait(self):
        """冷启动先去抖/探测；PB0脉冲2.2秒，释放后等待12秒而不阻塞CAN。"""
        self.assertEqual(self.tick(0), 0)
        self.assertEqual(self.tick(5999), 0)
        self.assertEqual(self.tick(6000), KEY | BLOCK | INVALIDATE)
        self.assertEqual(self.tick(8199), KEY | BLOCK)
        self.assertEqual(self.tick(8200), BLOCK)
        self.assertEqual(self.tick(20199), BLOCK)
        self.assertEqual(self.tick(20200), RESTART)

    def test_module_repower_without_mcu_reset(self):
        """曾在线不再永久禁止开机：MCU保留运行、模块掉电后仍可重新触发。"""
        self.assertEqual(self.tick(10000, 2, True, 0), 0)
        self.assertEqual(self.tick(10001), 0)
        self.assertEqual(self.tick(12000), 0)
        self.assertEqual(self.tick(16000), KEY | BLOCK | INVALIDATE)

    def test_three_attempts_then_cooldown_and_late_power_return(self):
        """12V长时间缺失时不能永久锁死，也不能连续按键；三次后冷却120秒。"""
        self.tick(0)
        for start in (6000, 36000, 66000):
            self.assertEqual(self.tick(start), KEY | BLOCK | INVALIDATE)
            self.assertEqual(self.tick(start + 2200), BLOCK)
            self.assertEqual(self.tick(start + 14200), RESTART)
            self.assertEqual(self.tick(start + 14201), 0)
        self.assertEqual(self.tick(185999), 0)
        self.assertEqual(self.tick(186000), KEY | BLOCK | INVALIDATE)

    def test_recent_reply_and_sim_error_do_not_restart(self):
        """AT ERROR同样证明模块有响应，无SIM/未注册网络不触发开关机。"""
        for now in range(0, 300001, 1000):
            self.assertEqual(self.tick(now, 1, True, 0), 0)

    def test_unknown_status_does_not_operate_power(self):
        """ADC无效不能当关机；恢复低电平后必须重新完整去抖。"""
        self.tick(0)
        self.assertEqual(self.tick(6000, 0), 0)
        self.assertEqual(self.tick(7000), 0)
        self.assertEqual(self.tick(8999), 0)
        self.assertEqual(self.tick(9000), KEY | BLOCK | INVALIDATE)

    def test_transient_low_or_single_timeout_is_ignored(self):
        """抖动和单次AT丢包不应使模块重新开机。"""
        self.tick(5000)
        self.assertEqual(self.tick(6500, 2), 0)
        self.assertEqual(self.tick(6501), 0)
        self.assertEqual(self.tick(8501, failures=1), 0)
        self.assertEqual(self.tick(8502), KEY | BLOCK | INVALIDATE)

    def test_responding_module_shortens_boot_wait(self):
        """脉冲结束后收到应答即可重启AT初始化，不必空等12秒。"""
        self.tick(0)
        self.tick(6000)
        self.assertEqual(self.tick(8200, 2, True, 0), RESTART)
        self.assertEqual(self.tick(8201, 2, True, 0), 0)

    def test_high_status_silent_module_reset_is_rate_limited(self):
        """STATUS高却长期无应答时仅受限复位，不能误发关机按键。"""
        self.assertEqual(self.tick(59999, 2), 0)
        self.assertEqual(self.tick(60000, 2), RESET | BLOCK | INVALIDATE)
        self.assertEqual(self.tick(60149, 2), RESET | BLOCK)
        self.assertEqual(self.tick(60150, 2), BLOCK)
        self.assertEqual(self.tick(72150, 2), RESTART)
        self.assertEqual(self.tick(179999, 2), 0)
        self.assertEqual(self.tick(180000, 2), RESET | BLOCK | INVALIDATE)

    def test_brief_success_does_not_bypass_key_minimum_interval(self):
        """短暂恢复后又掉电，也必须保持两次PWRKEY之间至少30秒。"""
        self.tick(0)
        self.tick(6000)
        self.assertEqual(self.tick(8200, 2, True, 0), RESTART)
        self.assertEqual(self.tick(8201, 2, True, 0), 0)
        self.assertEqual(self.tick(15000), 0)
        self.assertEqual(self.tick(17000), 0)
        self.assertEqual(self.tick(35999), 0)
        self.assertEqual(self.tick(36000), KEY | BLOCK | INVALIDATE)

    def test_millisecond_counter_wrap(self):
        """49.7天毫秒计数回绕后，启动期限和脉冲宽度仍然正确。"""
        base = 0xFFFFFF00
        self.lib.Ec200uPowerStart(base)
        self.tick(base)
        self.assertEqual(self.tick(base + 5999), 0)
        self.assertEqual(self.tick(base + 6000), KEY | BLOCK | INVALIDATE)
        self.assertEqual(self.tick(base + 8200), BLOCK)

    def test_driver_wiring_and_error_liveness(self):
        """结构检查：独立状态机接入AT主循环，累计超时与连续超时分离。"""
        text = (ROOT/"Can_App/Firmware/Drivers/Ec200u/ec200u.c").read_text(encoding="utf-8")
        self.assertNotIn("power_attempted", text)
        self.assertIn("if (PowerTick(now)) return;", text)
        self.assertIn("if (failures < 255U) ++failures;", text)
        self.assertIn("state.ever_ok = reply_seen = 0U;", text)
        error = text.split('else if (strstr(line, "ERROR"))', 1)[1].split("else if", 1)[0]
        self.assertIn("reply_seen = 1U;", error)
        self.assertIn("failures = 0U;", error)


if __name__ == "__main__":
    unittest.main()
