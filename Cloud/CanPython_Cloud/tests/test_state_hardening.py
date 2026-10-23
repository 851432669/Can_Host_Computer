"""状态缓存防篡改回归：所有状态由临时 Ed25519 密钥签发。"""
import base64
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.cloud_auth.authorization_state import AuthorizationStateStore
from app.cloud_auth.crypto import canonical_json


class StateHardeningTests(unittest.TestCase):
    def setUp(self):
        """创建隔离缓存，不读取真实许可证、私钥或账号。"""
        self.temp = tempfile.TemporaryDirectory()
        self.key = Ed25519PrivateKey.generate()
        self.store = AuthorizationStateStore(Path(self.temp.name), self.key.public_key())
        self.active = self.envelope()
        self.store.apply(self.active, "TEST-MACHINE")
        self.license = {"username": "qa", "user_id": "qa-id", "authorization_generation": 1,
                        "license_id": "test-license"}

    def tearDown(self):
        """短连接全部释放后清理测试目录。"""
        self.store.close()
        self.temp.cleanup()

    def envelope(self, generation=1, status="ACTIVE", **extra):
        """只生成测试签名，涵盖正常、撤销、不同账号及机器场景。"""
        payload = {"format": "STM32_CAN_AUTH_STATE_V1", "username": "qa", "user_id": "qa-id",
                   "machine_id": "TEST-MACHINE", "authorization_generation": generation,
                   "status": status, "license_id": "test-license" if status == "ACTIVE" else None}
        payload.update(extra)
        return {"payload": payload, "signature": base64.b64encode(self.key.sign(canonical_json(payload))).decode()}

    def update(self, clause, args):
        """修改本项临时缓存模拟本地文件篡改，始终显式关闭 SQLite。"""
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("UPDATE authorization_states SET " + clause + " WHERE username_normalized='qa'", args)
            db.commit()

    def test_unsigned_reactivation_of_revoked_account_is_rejected(self):
        """签名仍为 REVOKED 时，改状态、代数和许可证 ID 也不能恢复历史许可证。"""
        self.store.apply(self.envelope(2, "REVOKED"), "TEST-MACHINE")
        self.update("status=?,generation=?,license_id=?", ("ACTIVE", 1, "test-license"))
        with self.assertRaisesRegex(ValueError, "校验失败"):
            self.store.require_current(self.license, "TEST-MACHINE")

    def test_signed_content_tampering_and_cross_account_swap_are_rejected(self):
        """不能修改签名载荷，也不能用另一个账号的有效签名替换缓存。"""
        changed = json.loads(json.dumps(self.active))
        changed["payload"]["authorization_generation"] = 100
        for envelope in (changed, self.envelope(username="other")):
            with self.subTest(envelope=envelope["payload"]["username"]):
                self.update("signed_envelope=?", (json.dumps(envelope),))
                with self.assertRaises(ValueError):
                    self.store.require_current(self.license, "TEST-MACHINE")

    def test_online_signed_state_repairs_unsigned_cache_but_not_generation_rollback(self):
        """在线新签名可修复派生缓存，比较的旧代数来自签名而非被改大的数字。"""
        self.update("generation=?", (9999,))
        self.store.apply(self.envelope(2), "TEST-MACHINE")
        self.store.require_current(dict(self.license, authorization_generation=2), "TEST-MACHINE")
        with self.assertRaisesRegex(ValueError, "回退"):
            self.store.apply(self.active, "TEST-MACHINE")

    def test_normal_cached_state_still_works(self):
        """已有完整签名状态无需重发许可证即可继续校验。"""
        self.store.require_current(self.license, "TEST-MACHINE")

    def test_wrong_user_id_or_machine_is_rejected(self):
        """账号名一致也不能复用其他账号 ID 或机器的状态。"""
        with self.assertRaises(ValueError):
            self.store.require_current(dict(self.license, user_id="another-id"), "TEST-MACHINE")
        with self.assertRaises(ValueError):
            self.store.require_current(self.license, "ANOTHER-MACHINE")


if __name__ == "__main__":
    unittest.main()
