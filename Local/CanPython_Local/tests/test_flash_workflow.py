"""不连接 STM32 的烧录流程测试，验证断点、认证失败和最终确认顺序。"""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from app.domain.protocol import (
    APP_PRIMARY_ADDRESS, APP_SECONDARY_ADDRESS, APP_VERSION_DESCRIPTOR_MAGIC,
    APP_VERSION_DESCRIPTOR_TRAILER, CMD_DATA, CMD_FINISH, CMD_START, BootloaderError,
)
from app.services.bootloader import CanBootHost
from tests.hex_fixture import write_hex


def _firmware() -> bytes:
    """构造跨越两个 1 KiB 块且带版本描述符的 Primary 链接固件。"""
    image = bytearray(b"\xFF" * 1100)
    struct.pack_into("<II", image, 0, 0x20005000, APP_PRIMARY_ADDRESS + 0x41)
    version = 1_002_003
    struct.pack_into("<IIII", image, 16, APP_VERSION_DESCRIPTOR_MAGIC,
                     version, (~version) & 0xFFFFFFFF, APP_VERSION_DESCRIPTOR_TRAILER)
    return bytes(image)


class FlashWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        """使用临时文件及模拟 CAN 应答，不读取真实设备或用户密钥。"""
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.firmware = Path(self.directory.name) / "Primary.hex"
        write_hex(self.firmware, _firmware())
        self.host = CanBootHost.__new__(CanBootHost)
        self.host.prepare_update = Mock()
        self.host.get_target_address = Mock(return_value=APP_SECONDARY_ADDRESS)
        self.host.get_progress = Mock(return_value=(256, 1024))
        self.host.send_security_metadata = Mock()
        self.host._wait_app_confirmation = Mock()
        self.requests = []
        self.finish_status = 0
        self.resume = (256, 1024)

        def request(_can_id, payload, command, **_kwargs):
            """返回下一个包号与累计字节数，模拟 Boot 的持久化下载断点。"""
            self.requests.append((command, payload))
            if command == CMD_START:
                return (0, *self.resume)
            if command == CMD_DATA:
                _, sequence, count = struct.unpack_from("<BHB", payload)
                return 0, sequence, sequence * 4 + count
            if command == CMD_FINISH:
                return self.finish_status, 0, 0
            raise AssertionError(f"意外命令：{command}")

        self.host._request = request

    def test_resume_then_finish_then_confirm_expected_version(self) -> None:
        """续传不重发已提交块，只有 FINISH 成功才等待预期版本 CONFIRM。"""
        progress = []
        self.host.flash(self.firmware,
                        progress=lambda done, total: progress.append((done, total)))
        sequences = [struct.unpack_from("<H", payload, 1)[0]
                     for command, payload in self.requests if command == CMD_DATA]
        self.assertEqual(sequences, list(range(256, 275)))
        self.assertEqual(progress[0], (1024, 1100))
        self.assertEqual(progress[-1], (1100, 1100))
        self.assertEqual(self.requests[-1][0], CMD_FINISH)
        self.host._wait_app_confirmation.assert_called_once_with(
            expected_version_code=1_002_003)

    def test_bin_is_rejected_before_device_enters_boot(self) -> None:
        """不支持的文件格式不能触发复位到 Boot 或写入安全参数。"""
        path = Path(self.directory.name) / "Primary.bin"
        path.write_bytes(_firmware())
        with self.assertRaisesRegex(BootloaderError, "仅支持 HEX"):
            self.host.flash(path)
        self.host.prepare_update.assert_not_called()
        self.host.get_target_address.assert_not_called()
        self.host.send_security_metadata.assert_not_called()
        self.assertEqual(self.requests, [])

    def test_hmac_failure_never_confirms_success(self) -> None:
        """认证失败必须保留 0x12 与 0x08，不能进入成功确认或审计。"""
        self.finish_status = 0x08
        with self.assertRaisesRegex(BootloaderError, "0x12.*0x08"):
            self.host.flash(self.firmware)
        self.host._wait_app_confirmation.assert_not_called()

    def test_invalid_resume_prevents_data_write(self) -> None:
        """包号与已写字节不对应时立即停止，不能向错误断点继续写入。"""
        self.resume = (1, 1024)
        with self.assertRaisesRegex(BootloaderError, "断点无效"):
            self.host.flash(self.firmware)
        self.assertEqual([command for command, _ in self.requests], [CMD_START])

    def test_confirm_failure_is_propagated(self) -> None:
        """100% 传输不是最终成功，试运行确认失败必须继续上报失败。"""
        self.host._wait_app_confirmation.side_effect = BootloaderError("CONFIRM失败")
        with self.assertRaisesRegex(BootloaderError, "CONFIRM失败"):
            self.host.flash(self.firmware)


if __name__ == "__main__":
    unittest.main()
