"""Primary/Secondary Swap固件格式回归测试。"""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from app.domain.protocol import APP_PRIMARY_ADDRESS, APP_SECONDARY_ADDRESS, BootloaderError
from app.firmware_tools.codec import load_firmware, make_secure_image
from tests.hex_fixture import write_hex


class PrimarySwapFirmwareTests(unittest.TestCase):
    @staticmethod
    def _image(reset_address: int) -> bytes:
        image = bytearray(b"\xFF" * 128)
        struct.pack_into("<II", image, 0, 0x20005000, reset_address | 1)
        return bytes(image)

    def test_primary_linked_hex_is_valid_for_secondary_download(self) -> None:
        """实际写入 Secondary 时仍接受按 Primary 地址链接的唯一 HEX。"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "CAN_App_Primary.hex"
            image = self._image(APP_PRIMARY_ADDRESS + 0x40)
            write_hex(path, image)
            self.assertEqual(
                load_firmware(path, APP_SECONDARY_ADDRESS), image
            )

    def test_legacy_b_linked_hex_is_rejected(self) -> None:
        """Swap生产模式禁止继续选择按旧B地址链接的固件。"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy_b.hex"
            write_hex(path, self._image(APP_SECONDARY_ADDRESS + 0x40), APP_SECONDARY_ADDRESS)
            with self.assertRaises(BootloaderError):
                load_firmware(path)

    def test_bin_and_ihx_are_rejected_even_with_valid_firmware(self) -> None:
        """底层拒绝旧格式；将二进制改名成 HEX 也不能绕过行校验。"""
        with tempfile.TemporaryDirectory() as temp:
            for suffix in (".bin", ".ihx", ".hex"):
                with self.subTest(suffix=suffix):
                    path = Path(temp) / ("firmware" + suffix)
                    path.write_bytes(self._image(APP_PRIMARY_ADDRESS + 0x40))
                    with self.assertRaises(BootloaderError):
                        load_firmware(path)

    def test_hex_checksum_and_uppercase_extension(self) -> None:
        """HEX 大写扩展名可用；被篡改的行必须在发送固件前被拒绝。"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "firmware.HEX"
            image = self._image(APP_PRIMARY_ADDRESS + 0x40)
            write_hex(path, image)
            self.assertEqual(load_firmware(path), image)
            lines = path.read_text(encoding="ascii").splitlines()
            lines[1] = lines[1][:-2] + ("00" if lines[1][-2:] != "00" else "01")
            path.write_text("\n".join(lines) + "\n", encoding="ascii")
            with self.assertRaisesRegex(BootloaderError, "校验和"):
                load_firmware(path)

    def test_hmac_identity_uses_physical_download_address(self) -> None:
        """同一Primary镜像写不同物理区时认证元数据必须不同。"""
        firmware = self._image(APP_PRIMARY_ADDRESS + 0x40)
        aes_key = bytes(range(16))
        hmac_key = bytes(range(32))
        primary = make_secure_image(firmware, APP_PRIMARY_ADDRESS, aes_key, hmac_key)
        secondary = make_secure_image(firmware, APP_SECONDARY_ADDRESS, aes_key, hmac_key)
        self.assertNotEqual(primary[2], secondary[2])


if __name__ == "__main__":
    unittest.main()
