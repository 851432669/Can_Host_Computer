"""授权许可证大小与 CANLIC01 长度边界回归。

覆盖：完整 blob 大小上限（bytes 与文件路径两类入口）、固定头最小长度、
密文最小空间、声明长度一致性；stat 仅是早期判断，读取本身必须有界。
全部使用临时目录与临时密钥，拒绝后不修改、不删除原文件。
"""

import struct
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.cloud_auth.crypto import (
    MAGIC,
    MAX_LICENSE_BLOB_BYTES,
    MIN_LICENSE_BLOB_BYTES,
    decrypt_license,
)
from app.cloud_auth.input_limits import read_license_limited
from app.cloud_auth.license_service import CloudLicenseService
from app.cloud_auth.machine_keys import MachineKeyStore
from app.cloud_auth.offline_password import hash_offline_password
from app.cloud_auth.service import CloudAuthenticationService
from tests.test_cloud_license import activate
from tests.test_license_format_boundaries import craft_license, signed_envelope


def junk_blob(size, with_magic=False):
    """构造指定长度、不含有效内容的 blob；with_magic 时以正式 magic 开头。"""
    prefix = MAGIC if with_magic else b"J"
    return prefix + b"\x00" * (size - len(prefix))


class LicenseSizeLimitTests(unittest.TestCase):
    def setUp(self):
        """每个用例独立的临时目录、机器密钥与服务器签名密钥。"""
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.signing = Ed25519PrivateKey.generate()
        self.keys = MachineKeyStore(self.folder)
        self.service = CloudLicenseService(
            data_dir=self.folder, signing_public_key=self.signing.public_key()
        )

    def tearDown(self):
        self.service.close()
        self.temp.cleanup()

    def valid_payload(self):
        """正向对照使用的标准许可证载荷（含中文字段验证字节计数）。"""
        now = datetime.now(timezone.utc)
        return {
            "format": "STM32_CAN_CLOUD_LICENSE_V1",
            "license_id": "license-size-1",
            "user_id": "user-size", "username": "size-tester",
            "display_name": "大小边界测试员", "role": "USER",
            "permissions": ["flash.execute"],
            "machine_id": self.keys.machine_id,
            "not_before": now.isoformat(),
            "expires_at": (now + timedelta(days=1)).isoformat(),
            "license_version": 1, "authorization_generation": 1,
            "issued_at": now.isoformat(),
            "offline_password_hash": hash_offline_password("offline-secret"),
        }

    def test_valid_license_still_installs_and_logs_in(self):
        """正向对照：上限内的合法许可证可安装并离线登录。"""
        payload = self.valid_payload()
        blob = craft_license(signed_envelope(payload, self.signing), self.keys.public_key())
        self.service.install(blob)
        activate(self.service, self.signing, payload)
        self.assertEqual(
            self.service.offline_login("size-tester", "offline-secret").username,
            "size-tester",
        )

    def test_bytes_input_over_limit_rejected_before_expensive_steps(self):
        """bytes 入口超限在解密前拒绝；上限内不被大小规则拒绝。"""
        with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
            self.service.install(junk_blob(MAX_LICENSE_BLOB_BYTES + 1))
        # 恰在上限与上限-1：不因大小被拒，进入后续校验后按解密失败拒绝。
        for size in (MAX_LICENSE_BLOB_BYTES, MAX_LICENSE_BLOB_BYTES - 1):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                    self.service.install(junk_blob(size, with_magic=True))

    def test_file_read_over_limit_rejected_and_file_preserved(self):
        """文件路径超限拒绝；账号文件与旧版共享文件都必有界，原文件字节不变。"""
        oversize = self.folder / "offline_size-tester.canlic"
        oversize.write_bytes(junk_blob(MAX_LICENSE_BLOB_BYTES + 32))
        before = oversize.read_bytes()
        with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
            self.service.store.read_license("size-tester")
        with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
            self.service.offline_login("size-tester", "offline-secret")
        self.assertEqual(oversize.read_bytes(), before)

    def test_legacy_fallback_read_is_bounded(self):
        """旧版共享许可证回退路径同样有界。"""
        legacy = self.service.store.license_path
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_bytes(junk_blob(MAX_LICENSE_BLOB_BYTES + 32))
        with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
            self.service.store.read_license("size-tester", allow_legacy=True)

    def test_explicit_path_offline_login_is_bounded(self):
        """显式 license_path 的离线登录读取有界，且失败不改动原文件。"""
        explicit = self.folder / "explicit.canlic"
        explicit.write_bytes(junk_blob(MAX_LICENSE_BLOB_BYTES + 32))
        before = explicit.read_bytes()
        with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
            self.service.offline_login("size-tester", "offline-secret", explicit)
        self.assertEqual(explicit.read_bytes(), before)

    def test_bounded_read_ignores_stat_hint(self):
        """stat 报小而实际数据更大时仍有界拒绝：不依赖 stat 作为防线。"""
        huge = self.folder / "huge.canlic"
        huge.write_bytes(junk_blob(MAX_LICENSE_BLOB_BYTES + 4096))
        fake = SimpleNamespace(st_size=8)
        with patch.object(Path, "stat", return_value=fake):
            with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
                read_license_limited(huge)
        # 上限内文件在 stat 被干扰时仍正常读取。
        small = self.folder / "small.canlic"
        small.write_bytes(b"CANLIC01-small")
        with patch.object(Path, "stat", return_value=fake):
            self.assertEqual(read_license_limited(small), b"CANLIC01-small")

    def test_incomplete_header_rejected(self):
        """短于固定头的 blob 统一安全拒绝（0..71 字节）。"""
        for size in (0, 1, 20, 40, 60, MIN_LICENSE_BLOB_BYTES - 1):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                    decrypt_license(self.length_blob(0, 0)[:size], self.keys.private_key(),
                                    self.signing.public_key(), self.keys.machine_id)

    def length_blob(self, declared, actual):
        """真实非零公钥 + salt(16) + nonce(12)，声明长度准确位于偏移68，不误写到密文区。"""
        public = self.keys.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return MAGIC + public + b"\x00" * 28 + struct.pack(">I", declared) + b"\x00" * actual

    def assert_length_rejected_before_exchange(self, blob):
        """错误长度必须在密钥交换前拒绝，不接受后续密码算法报错冒充边界检查。"""
        private = Mock()
        private.exchange.side_effect = AssertionError("错误长度不应进入密钥交换")
        with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
            decrypt_license(blob, private, self.signing.public_key(), self.keys.machine_id)
        private.exchange.assert_not_called()

    def test_ciphertext_below_gcm_tag_minimum_rejected(self):
        """声明长度与实际一致但密文短于GCM标签最小空间时拒绝。"""
        for length in (0, 8, 15):
            with self.subTest(length=length):
                self.assert_length_rejected_before_exchange(self.length_blob(length, length))

    def test_declared_length_mismatch_rejected(self):
        """声明长度与实际密文长度不一致（含32位最大值）时拒绝。"""
        for declared, actual in ((0xFFFFFFFF, 16), (16, 32)):
            with self.subTest(declared=declared, actual=actual):
                blob = self.length_blob(declared, actual)
                self.assertEqual(struct.unpack(">I", blob[68:72])[0], declared)
                self.assert_length_rejected_before_exchange(blob)

    def test_service_second_read_is_bounded(self):
        """Cloud 服务层离线登录的第二次读文件同样有界。"""
        oversize = self.folder / "second-read.canlic"
        oversize.write_bytes(junk_blob(MAX_LICENSE_BLOB_BYTES + 32))
        auth = CloudAuthenticationService(data_dir=self.folder)
        fake_login = SimpleNamespace()
        with patch.object(CloudLicenseService, "offline_login", return_value=fake_login):
            with self.assertRaisesRegex(ValueError, "超过 1 MiB"):
                auth.offline_login("size-tester", "offline-secret", oversize)


if __name__ == "__main__":
    unittest.main()
