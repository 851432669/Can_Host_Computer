"""Primary/Secondary Swap固件格式回归测试。"""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from app.domain.protocol import APP_PRIMARY_ADDRESS, APP_SECONDARY_ADDRESS, BootloaderError
from app.firmware_tools.codec import load_firmware, make_secure_image


class PrimarySwapFirmwareTests(unittest.TestCase):
    @staticmethod
    def _image(reset_address: int) -> bytes:
        image = bytearray(b"\xFF" * 128)
        struct.pack_into("<II", image, 0, 0x20005000, reset_address | 1)
        return bytes(image)

    def test_primary_linked_bin_is_valid_for_secondary_download(self) -> None:
        """实际写入Secondary时仍必须接受按Primary地址链接的唯一BIN。"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "CAN_App_Primary.bin"
            path.write_bytes(self._image(APP_PRIMARY_ADDRESS + 0x40))
            self.assertEqual(
                load_firmware(path, APP_SECONDARY_ADDRESS), path.read_bytes()
            )

    def test_legacy_b_linked_bin_is_rejected(self) -> None:
        """Swap生产模式禁止继续选择按旧B地址链接的固件。"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy_b.bin"
            path.write_bytes(self._image(APP_SECONDARY_ADDRESS + 0x40))
            with self.assertRaises(BootloaderError):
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
