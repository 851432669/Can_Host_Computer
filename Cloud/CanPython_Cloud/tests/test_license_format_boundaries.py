"""异常格式离线许可证的安全拒绝回归。

全部用例使用临时目录与临时密钥，通过 CloudLicenseService.install 实际到达
解密解析边界；不是用随机密文冒充，而是构造“可解密且签名可验证但结构错误”
的输入，验证拒绝路径不抛出未归一化的 TypeError/AttributeError/KeyError。
"""

import base64
import os
import struct
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.cloud_auth.crypto import AAD, MAGIC, _key, canonical_json
from app.cloud_auth.license_service import CloudLicenseService
from app.cloud_auth.machine_keys import MachineKeyStore
from app.cloud_auth.offline_password import hash_offline_password


def craft_license(envelope_value, machine_public_key):
    """按正式许可证封装格式加密任意信封内容，保证能够通过机器私钥解密。"""
    ephemeral = X25519PrivateKey.generate()
    public_raw = ephemeral.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    salt, nonce = os.urandom(16), os.urandom(12)
    ciphertext = AESGCM(_key(ephemeral.exchange(machine_public_key), salt)).encrypt(
        nonce, canonical_json(envelope_value), AAD
    )
    return MAGIC + public_raw + salt + nonce + struct.pack(">I", len(ciphertext)) + ciphertext


def signed_envelope(payload, signing):
    """构造签名真实有效的信封：即使结构错误，签名验证本身可以通过。"""
    return {
        "payload": payload,
        "signature": base64.b64encode(
            signing.sign(canonical_json(payload))
        ).decode("ascii"),
    }


class LicenseFormatBoundaryTests(unittest.TestCase):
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

    def valid_payload(self, **overrides):
        """合法正向对照使用的标准许可证载荷；覆盖项仅用于构造缺陷。"""
        payload = {
            "format": "STM32_CAN_CLOUD_LICENSE_V1",
            "license_id": "license-format-1",
            "user_id": "user-format", "username": "format-tester",
            "display_name": "格式测试", "role": "USER",
            "permissions": ["flash.execute"],
            "machine_id": self.keys.machine_id,
            "not_before": datetime.now(timezone.utc).isoformat(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "license_version": 1, "authorization_generation": 1,
            "issued_at": datetime.now(timezone.utc).isoformat(),
            "offline_password_hash": hash_offline_password("offline-secret"),
        }
        payload.update(overrides)
        return payload

    def test_valid_license_still_installs(self):
        """正向对照：结构合法的许可证仍可正常安装。"""
        payload = self.valid_payload()
        blob = craft_license(signed_envelope(payload, self.signing), self.keys.public_key())
        self.service.install(blob)
        self.assertTrue((self.folder / "offline_format-tester.canlic").exists())

    def test_non_object_envelope_is_rejected(self):
        """解密成功但信封不是JSON对象时，安全拒绝而不是抛TypeError。"""
        for envelope in ([1, 2, 3], "plain-text", 42, None, True):
            with self.subTest(envelope=envelope):
                blob = craft_license(envelope, self.keys.public_key())
                with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                    self.service.install(blob)

    def test_signature_valid_but_payload_not_object_is_rejected(self):
        """签名真实有效但载荷不是对象时，安全拒绝而不是抛AttributeError。"""
        for payload in ([1, 2, 3], "payload-text", 7, None):
            with self.subTest(payload=payload):
                blob = craft_license(
                    signed_envelope(payload, self.signing), self.keys.public_key()
                )
                with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                    self.service.install(blob)

    def test_signature_not_string_is_rejected(self):
        """签名字段不是字符串时，安全拒绝而不是抛TypeError。"""
        payload = self.valid_payload()
        for signature in (123, None, ["list"]):
            with self.subTest(signature=signature):
                blob = craft_license(
                    {"payload": payload, "signature": signature}, self.keys.public_key()
                )
                with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                    self.service.install(blob)

    def test_missing_structural_fields_are_rejected_with_clear_message(self):
        """签名有效但关键结构字段缺失时，给出可理解提示而不是KeyError。"""
        for field in ("machine_id", "not_before", "expires_at"):
            with self.subTest(field=field):
                payload = self.valid_payload()
                del payload[field]
                blob = craft_license(
                    signed_envelope(payload, self.signing), self.keys.public_key()
                )
                with self.assertRaisesRegex(ValueError, "数据不完整"):
                    self.service.install(blob)

    def test_machine_mismatch_keeps_original_message(self):
        """机器不符的原语义保持不变：仍提示不属于当前电脑。"""
        payload = self.valid_payload(machine_id="PC-OTHERMACHINE")
        blob = craft_license(signed_envelope(payload, self.signing), self.keys.public_key())
        with self.assertRaisesRegex(ValueError, "不属于当前电脑"):
            self.service.install(blob)

    def test_truncated_license_is_rejected(self):
        """文件头被截断的许可证安全拒绝，不泄漏struct.error等原始异常。"""
        payload = self.valid_payload()
        blob = craft_license(signed_envelope(payload, self.signing), self.keys.public_key())
        for size in (0, 20, 40, 60):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "解密或签名验证失败"):
                    self.service.install(blob[:size])


if __name__ == "__main__":
    unittest.main()
