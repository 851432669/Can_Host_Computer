"""原生密钥运算接口回归：黄金向量来自变更前的合成固件，不含原始密钥。"""
import hashlib
import unittest
from unittest.mock import patch
from app.domain.protocol import APP_MAX_SIZE, APP_PRIMARY_ADDRESS, APP_SECONDARY_ADDRESS
from app.security.firmware_keys import prepare_firmware_image, open_firmware_image


class FirmwareOperationTests(unittest.TestCase):
    def test_previous_protocol_golden_vector_is_byte_identical(self):
        """逐字节锁定 AES-CTR、确定性 nonce、HMAC 和 CRC，设备无需更新。"""
        image = bytes(range(77))
        cipher, nonce, tag, crc = prepare_firmware_image(image, APP_SECONDARY_ADDRESS)
        self.assertEqual(cipher.hex(), "191bd46164e0c1806fc6e9037a88d17ff301f645b3b378250156d46692504d1b8e82100b42a5e033121328749f97650c9c61a226840fb324336c203c2514c02191e93930cf5aa2c2b445379c71")
        self.assertEqual(nonce.hex(), "1d65fca4b2bc254f6307916b297b8bb9")
        self.assertEqual(tag.hex(), "a6ac08def5f5f8f006195135a36e9782c20edbbc591686dfc7939ab149840f2b")
        self.assertEqual(crc, 1559985790)
        self.assertEqual(open_firmware_image(cipher, APP_SECONDARY_ADDRESS, nonce, tag, crc), image)

    def test_full_slot_golden_vector_and_repeatability(self):
        """44KiB 上限与历史实现一致，同镜像稳定续传，输出不含密钥。"""
        image = bytes(range(256)) * 176
        self.assertEqual(len(image), APP_MAX_SIZE)
        packed = prepare_firmware_image(image, APP_SECONDARY_ADDRESS)
        cipher, nonce, tag, crc = packed
        self.assertEqual(hashlib.sha256(cipher).hexdigest(), "122407a2f721df27b6dcd8c1c7239e3ceed50308becda71d90cc917011ae06a7")
        self.assertEqual(nonce.hex(), "d23e5a06379771362295b0961469d767")
        self.assertEqual(tag.hex(), "ed297cbe24ac7ca25381983f5fd045131faf65805eaca22bb00098f3fc54f7e3")
        self.assertEqual(crc, 3762093139)
        self.assertEqual(packed, prepare_firmware_image(image, APP_SECONDARY_ADDRESS))
        self.assertEqual(open_firmware_image(cipher, APP_SECONDARY_ADDRESS, nonce, tag, crc), image)

    def test_image_identity_and_physical_target_are_authenticated(self):
        """镜像变更更换 nonce；槽位地址被认证，不能把 Secondary 的包搬到其他目标。"""
        image = bytes(range(77))
        first = prepare_firmware_image(image, APP_PRIMARY_ADDRESS)
        second = prepare_firmware_image(image, APP_SECONDARY_ADDRESS)
        changed = prepare_firmware_image(image+b"0", APP_SECONDARY_ADDRESS)
        self.assertNotEqual(first[2], second[2])
        self.assertNotEqual(second[1], changed[1])
        with self.assertRaisesRegex(ValueError, "认证失败"):
            open_firmware_image(second[0], APP_PRIMARY_ADDRESS, *second[1:])

    def test_untrusted_sizes_addresses_and_metadata_fail_closed(self):
        """类型/容量/地址及认证参数在密码库前拒绝，不返回部分明文。"""
        for data in (None, "text", bytearray(8), b"", bytes(7), bytes(APP_MAX_SIZE+1)):
            with self.subTest(size=type(data).__name__), self.assertRaises(ValueError):
                prepare_firmware_image(data, APP_SECONDARY_ADDRESS)
        for address in (None, True, "0x08013000", 0, 0x08000000, 0xFFFFFFFF):
            with self.subTest(address=address), self.assertRaises(ValueError):
                prepare_firmware_image(bytes(8), address)
        cipher, nonce, tag, crc = prepare_firmware_image(bytes(128), APP_SECONDARY_ADDRESS)
        for values in ((nonce[:-1], tag, crc), (nonce, tag[:-1], crc),
                       (nonce, tag, -1), (nonce, tag, True), (nonce, tag, 2**32)):
            with self.assertRaisesRegex(ValueError, "元数据"):
                open_firmware_image(cipher, APP_SECONDARY_ADDRESS, *values)

    def test_tampering_rejected_and_crc_defense_is_exercised(self):
        """篡改真实密文/标签/CRC 先被认证拦截；单独注入认证结果检查纵深 CRC。"""
        cipher, nonce, tag, crc = prepare_firmware_image(bytes(128), APP_SECONDARY_ADDRESS)
        altered = bytes([cipher[0]^1])+cipher[1:]
        for values in ((altered, nonce, tag, crc), (cipher, nonce, bytes(32), crc),
                       (cipher, nonce, tag, crc^1)):
            with self.assertRaisesRegex(ValueError, "认证失败"):
                open_firmware_image(values[0], APP_SECONDARY_ADDRESS, *values[1:])
        with patch("app.security.firmware_keys.hmac.compare_digest", return_value=True):
            with self.assertRaisesRegex(ValueError, "CRC"):
                open_firmware_image(cipher, APP_SECONDARY_ADDRESS, nonce, tag, crc^1)
