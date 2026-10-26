"""检查内置固件密钥无文件依赖，且保持 Boot 兼容及审计指纹格式。"""
import hashlib
import importlib
import inspect
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.security import firmware_keys
from app.services.bootloader import CanBootHost
from app.storage import collect_firmware_audit
from tests.hex_fixture import write_hex


class InternalFirmwareKeysTests(unittest.TestCase):
    def test_keys_and_fingerprint_do_not_read_files(self):
        """即使文件读取全部失败，内部密钥的导入、获取与指纹计算仍可执行。"""
        with patch.object(Path, "read_bytes", side_effect=AssertionError("禁止文件读取")), \
             patch.object(Path, "read_text", side_effect=AssertionError("禁止文件读取")):
            importlib.reload(firmware_keys)
            self.assertEqual(firmware_keys.firmware_key_id(), "111AB22110DDED95")
            for name in ("get_firmware_keys", "_AES_KEY", "_HMAC_KEY"):
                self.assertFalse(hasattr(firmware_keys, name), "不应公开原始密钥入口")

    def test_internal_keys_match_boot_without_exposing_key_values(self):
        """通过布尔比较验证与 Boot 原开发密钥一致，失败信息不输出密钥原文。"""
        boot_header = Path(__file__).resolve().parents[3] / "Can_Boot/Core/Inc/boot_key.h"
        if not boot_header.is_file():
            self.skipTest("独立源码包不包含 Boot 密钥对照文件")
        text = boot_header.read_text(encoding="utf-8-sig")
        arrays = re.findall(r"static\s+const\s+uint8_t\s+\w+\[\d+\]\s*=\s*\{([^}]+)\}", text)
        keys = [bytes(int(item, 16) for item in re.findall(r"0x([0-9a-fA-F]{2})", values))
                for values in arrays]
        aes_keys, hmac_keys = [key for key in keys if len(key) == 16], [key for key in keys if len(key) == 32]
        self.assertTrue(any(hashlib.sha256(a+h).hexdigest()[:16].upper() == firmware_keys.firmware_key_id()
                            for a in aes_keys for h in hmac_keys), "内置密钥与 Boot 不匹配")

    def test_audit_uses_internal_fingerprint_without_key_path(self):
        """审计读取固件，但不需密钥文件参数；原文不进入元数据。"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.hex"
            import struct
            write_hex(path, struct.pack("<II", 0x20005000, 0x08008041) + bytes(64))
            metadata = collect_firmware_audit(str(path))
        self.assertEqual(metadata["key_id"], firmware_keys.firmware_key_id())
        self.assertNotIn("key_path", metadata)
        self.assertNotIn("aes_key", metadata)
        self.assertNotIn("hmac_key", metadata)

    def test_flash_api_and_packaging_have_no_external_key_dependency(self):
        """避免将旧密钥路径或资源打包重新引入升级服务。"""
        self.assertNotIn("key_path", inspect.signature(CanBootHost.flash).parameters)
        project = Path(__file__).resolve().parents[1]
        spec = (project / "CAN升级上位机.spec").read_text(encoding="utf-8-sig")
        self.assertNotIn("firmware_key.hex", spec)


if __name__ == "__main__":
    unittest.main()
