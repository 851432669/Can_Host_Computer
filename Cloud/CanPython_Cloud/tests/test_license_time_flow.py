"""真实加密验签后检查时间；服务器快照也采用相同边界。"""
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from app.cloud_auth.crypto import decrypt_license, issue_encrypted_license
from app.cloud_auth.operation_auth import validate_online_user


class LicenseTimeFlowTests(unittest.TestCase):
    def setUp(self):
        """临时密码学材料，仅内存数据，不迁移本机身份。"""
        self.signing = Ed25519PrivateKey.generate()
        self.machine = X25519PrivateKey.generate()
        self.now = datetime.now(timezone.utc)
        self.start = (self.now-timedelta(days=1)).isoformat()
        self.end = (self.now+timedelta(days=1)).isoformat()

    def decode(self, **overrides):
        """调用正式解密入口，确保结构错误不是被解密失败提前掩盖。"""
        payload = dict(machine_id="test-machine", not_before=self.start, expires_at=self.end)
        payload.update(overrides)
        blob = issue_encrypted_license(payload, self.machine.public_key(), self.signing)
        return decrypt_license(blob, self.machine, self.signing.public_key(), "test-machine")

    def test_malformed_time_is_friendly_and_valid_offset_survives(self):
        """缺少时区、错类型、无效日期统一拒绝，合法偏移仍可解密。"""
        for value in (None, [], 20260101, "", "2026-01-01T00:00:00", "2026-02-30T00:00:00Z"):
            for field in ("not_before", "expires_at"):
                with self.subTest(field=field, value=value):
                    with self.assertRaisesRegex(ValueError, "时间无效"):
                        self.decode(**{field: value})
        offset = (self.now-timedelta(hours=1)).astimezone(timezone(timedelta(hours=8))).isoformat()
        self.decode(not_before=offset)

    def test_future_reversed_and_exact_expiry_are_rejected(self):
        """有效服务器签名不豁免时间限制，到期瞬间拒绝离线许可证。"""
        with self.assertRaisesRegex(ValueError, "尚未生效"):
            self.decode(not_before=(self.now+timedelta(hours=1)).isoformat())
        with self.assertRaisesRegex(ValueError, "起止时间"):
            self.decode(not_before=self.end, expires_at=self.start)
        with patch("app.cloud_auth.crypto.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(self.end)
            with self.assertRaisesRegex(ValueError, "到期"):
                self.decode()

    def test_online_snapshot_uses_same_time_and_identity_boundaries(self):
        """登录和操作复核使用的公共函数拒绝错账号、未知角色与坏时间。"""
        user = dict(username="qa", public_id="qa-id", role="USER",
                    authorization_starts_at=self.start, authorization_expires_at=self.end)
        self.assertEqual(validate_online_user(user, "qa", "qa-id"), "USER")
        for changes in (dict(username="other"), dict(role="WEB_ADMIN"),
                        dict(authorization_starts_at=""), dict(authorization_expires_at=None),
                        dict(authorization_starts_at=self.end, authorization_expires_at=self.start)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_online_user(dict(user, **changes), "qa", "qa-id")
        with patch("app.cloud_auth.operation_auth.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(self.end)
            with self.assertRaisesRegex(ValueError, "到期"):
                validate_online_user(user, "qa", "qa-id")
