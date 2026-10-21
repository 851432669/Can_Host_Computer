"""通过真实上位机协议测试虚拟设备，禁止真实适配器参与。"""
import os
import tempfile
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

from app.canbus.hardware import open_can_bus
from app.domain.protocol import (
    APP_VERSION_DESCRIPTOR_MAGIC, APP_VERSION_DESCRIPTOR_TRAILER, BootloaderError,
)
from app.services.bootloader import CanBootHost
from app.simulation.store import SimulatorStore
from app.gui.config import gui_interface_names
from app.simulation.context import simulation_data_dir
from tests.hex_fixture import write_hex


class SimulationTests(unittest.TestCase):
    def setUp(self):
        """创建独立虚拟 STM32 与测试固件，保留真实协议和密码算法。"""
        self.directory = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {
            "CAN_SIMULATION_FAST": "1",
            "CAN_UPGRADE_DATA_DIR": self.directory.name,
        })
        self.environment.start()
        self.firmware = Path(self.directory.name) / "test.hex"
        version = 1000002
        image = bytearray(b"\xff" * 4096)
        struct.pack_into("<II", image, 0, 0x20005000, 0x08008101)
        struct.pack_into("<IIII", image, 32, APP_VERSION_DESCRIPTOR_MAGIC,
                         version, ~version & 0xffffffff, APP_VERSION_DESCRIPTOR_TRAILER)
        write_hex(self.firmware, image)

    def tearDown(self):
        """停止模拟标识并释放文件，测试不接触用户现有数据。"""
        self.environment.stop()
        self.directory.cleanup()

    def test_virtual_can_does_not_open_real_hardware(self):
        """普通硬件列表直接提供 Virtual CAN，打开时不会调用物理适配器工厂。"""
        with patch("app.canbus.hardware.can.Bus") as factory:
            bus = open_can_bus("virtual", "CAN1", 125000)
            bus.shutdown()
            factory.assert_not_called()
        self.assertIn("Virtual CAN", gui_interface_names())
        self.assertIn("PEAK PCAN", gui_interface_names())

    def test_flash_and_rollback_use_real_protocol(self):
        """实际发送安全参数与数据包，确认新版本后可回到虚拟旧版本。"""
        host = CanBootHost("virtual", "正常流程", 125000)
        try:
            self.assertIn("版本 1_0_0", host.detect_current_slot())
            progress = []
            host.flash(self.firmware, progress=lambda done, total: progress.append(done))
            self.assertEqual(progress[-1], 4096)
            self.assertIn("版本 1_0_2", host.detect_current_slot())
            host.rollback_app()
            self.assertIn("版本 1_0_0", host.detect_current_slot())
        finally:
            host.close()

    def test_interruption_survives_reopen_and_resumes(self):
        """第一次在 2 KB 故障中断，关闭总线后同一任务从持久化断点继续。"""
        host = CanBootHost("virtual", "传输中断（一次，可续传）", 125000)
        try:
            with self.assertRaises(BootloaderError):
                host.flash(self.firmware)
        finally:
            host.close()
        state = SimulatorStore(simulation_data_dir()).load()
        self.assertEqual(len(bytes.fromhex(state["cipher"])), 2048)
        # 清除内存设备注册，模拟整个上位机进程退出后重新打开。
        from app.simulation.bus import _devices
        _devices.pop(simulation_data_dir().resolve())
        host = CanBootHost("virtual", "传输中断（一次，可续传）", 125000)
        try:
            progress = []
            host.flash(self.firmware, progress=lambda done, total: progress.append(done))
            self.assertEqual(progress[0], 2048)
            self.assertIn("版本 1_0_2", host.detect_current_slot())
        finally:
            host.close()

    def test_auth_failure_does_not_replace_current_app(self):
        """强制认证拒绝走真实命令失败分支，当前虚拟正式版本保持不变。"""
        host = CanBootHost("virtual", "安全认证失败", 125000)
        try:
            with self.assertRaisesRegex(BootloaderError, "状态码=0x08"):
                host.flash(self.firmware)
            host.jump_app()
            self.assertIn("版本 1_0_0", host.detect_current_slot())
        finally:
            host.close()

    def test_rollback_lost_ack_recovers_without_second_swap(self):
        """模拟回滚应答丢失，真实恢复轮询最终找到已确认的上一版本。"""
        host = CanBootHost("virtual", "正常流程", 125000)
        try:
            host.flash(self.firmware)
        finally:
            host.close()
        host = CanBootHost("virtual", "回滚中模拟掉电", 125000)
        try:
            self.assertIn("确认运行", host.rollback_app())
            self.assertIn("版本 1_0_0", host.detect_current_slot())
        finally:
            host.close()

    def test_crc_rejection_and_unconfirmed_app_are_not_success(self):
        """检查另外两种故障场景：完整性失败不激活，未确认的新 App 恢复旧版本。"""
        host = CanBootHost("virtual", "CRC校验失败", 125000)
        try:
            with self.assertRaisesRegex(BootloaderError, "状态码=0x06"):
                host.flash(self.firmware)
            self.assertEqual(host.bus.device.state["version"], 1000000)
        finally:
            host.close()
        host = CanBootHost("virtual", "App启动确认失败", 125000)
        try:
            original_wait = host._wait_app_confirmation
            with patch.object(host, "_wait_app_confirmation",
                              side_effect=lambda **kwargs: original_wait(timeout=1.0, **kwargs)):
                with self.assertRaisesRegex(BootloaderError, "CONFIRM"):
                    host.flash(self.firmware)
            self.assertEqual(host.bus.device.state["version"], 1000000)
        finally:
            host.close()
if __name__ == "__main__":
    unittest.main()
