"""在线/离线写操作复核；使用临时签发密钥与假 HTTP，不访问公网或真实设备。"""
import base64
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.cloud_auth.api_client import CloudServerError
from app.cloud_auth.crypto import issue_encrypted_license, canonical_json
from app.cloud_auth.offline_password import hash_offline_password
from app.cloud_auth.service import CloudAuthenticationService


class OperationAuthorizationTests(unittest.TestCase):
    def setUp(self):
        """临时机器密钥与服务器签名，仅用于复验服务层边界。"""
        self.temp = tempfile.TemporaryDirectory()
        self.service = CloudAuthenticationService(data_dir=Path(self.temp.name))
        self.signing = Ed25519PrivateKey.generate()
        self.service.licenses.signing_public_key = self.signing.public_key()
        self.service.licenses.authorization_states.public_key = self.signing.public_key()
        now = datetime.now(timezone.utc)
        self.end = (now + timedelta(days=7)).isoformat()
        self.payload = {"format": "STM32_CAN_CLOUD_LICENSE_V1", "license_id": "license-1",
            "user_id": "qa-id", "username": "qa", "display_name": "QA", "role": "USER",
            "permissions": ["flash.execute"], "machine_id": self.service.machine_id,
            "not_before": (now-timedelta(minutes=1)).isoformat(), "expires_at": self.end,
            "license_version": 1, "authorization_generation": 1, "issued_at": now.isoformat(),
            "offline_password_hash": hash_offline_password("test-password")}
        self.install(self.payload)
        self.session = self.service.offline_login("qa", "test-password")
        self.service.api.heartbeat = Mock()

    def tearDown(self):
        """释放状态库后清理测试目录，不影响本机正式许可证。"""
        self.service.close()
        self.temp.cleanup()

    def state(self, generation=1, status="ACTIVE", license_id="license-1"):
        """模拟服务器 ACTIVE/REVOKED 签名状态。"""
        payload = {"format": "STM32_CAN_AUTH_STATE_V1", "user_id": "qa-id", "username": "qa",
                   "machine_id": self.service.machine_id, "authorization_generation": generation,
                   "status": status, "license_id": license_id}
        return {"payload": payload,
                "signature": base64.b64encode(self.signing.sign(canonical_json(payload))).decode()}

    def install(self, payload):
        """安装临时许可证和对应签名状态，遵循正式安装入口。"""
        blob = issue_encrypted_license(payload, self.service.licenses.keys.public_key(), self.signing)
        self.service.licenses.install(blob)
        self.service.licenses.apply_authorization_state(self.state(
            payload["authorization_generation"], license_id=payload["license_id"]))

    def online(self):
        """登录响应与心跳响应分开模拟，验证不能只相信登录时的 ADMIN。"""
        self.user = {"username": "qa", "display_name": "QA", "public_id": "qa-id",
                     "role": "DEVICE_ADMIN", "status": "ACTIVE", "authorization_expires_at": self.end}
        self.service.api.login = Mock(return_value={"user": self.user, "access_token": "fake-test-token"})
        session = self.service.online_login("qa", "test-password")
        self.service.api.heartbeat.return_value = {"user": dict(self.user)}
        return session

    def test_offline_rechecks_without_network_and_ignores_ui_role(self):
        """离线任务不强制联网；修改界面会话角色也不能获得管理员回滚权限。"""
        self.session.role = "ADMIN"
        self.service.authorize_operation(self.session, "flash")
        self.service.api.heartbeat.assert_not_called()
        with self.assertRaisesRegex(ValueError, "管理员"):
            self.service.authorize_operation(self.session, "rollback")

    def test_unregistered_session_cannot_borrow_valid_license(self):
        """仅构造同字段对象不代表已经通过密码认证。"""
        with self.assertRaisesRegex(ValueError, "会话无效"):
            self.service.authorize_operation(replace(self.session), "flash")

    def test_revocation_and_changed_password_block_existing_offline_session(self):
        """登录之后中止授权或更换密码签名，旧会话不能继续执行写操作。"""
        renewed = dict(self.payload, license_id="license-2", authorization_generation=2,
                       offline_password_hash=hash_offline_password("new-password"))
        self.install(renewed)
        with self.assertRaisesRegex(ValueError, "凭据已经更新"):
            self.service.authorize_operation(self.session, "flash")
        self.service.licenses.apply_authorization_state(self.state(3, "REVOKED", None))
        with self.assertRaisesRegex(ValueError, "已中止"):
            self.service.authorize_operation(self.session, "flash")

    def test_online_uses_current_server_role_and_expiry(self):
        """执行时刷新权限，登录后的降权和过期不会沿用旧快照。"""
        session = self.online()
        self.service.authorize_operation(session, "rollback")
        self.service.api.heartbeat.return_value = {"user": dict(self.user, role="USER")}
        with self.assertRaisesRegex(ValueError, "管理员"):
            self.service.authorize_operation(session, "rollback")
        self.service.api.heartbeat.return_value = {"user": dict(self.user,
            authorization_expires_at=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat())}
        with self.assertRaisesRegex(ValueError, "到期"):
            self.service.authorize_operation(session, "flash")

    def test_online_rejection_persists_signed_revocation(self):
        """操作前服务器确认撤销时立即保存状态，不能换离线模式继续使用旧许可证。"""
        session = self.online()
        self.service.api.heartbeat.side_effect = CloudServerError("账号授权已中止", status=403,
            code="USER_NOT_ACTIVE", response={"authorization_state": self.state(2, "REVOKED", None)})
        with self.assertRaises(ValueError):
            self.service.authorize_operation(session, "flash")
        with self.assertRaisesRegex(ValueError, "已中止"):
            self.service.licenses.offline_login("qa", "test-password")

    def test_online_future_grant_and_deleted_account_are_rejected(self):
        """期限尚未开始和已逻辑注销的账号，即使旧会话有效，也不能写设备。"""
        session = self.online()
        self.service.api.heartbeat.return_value = {"user": dict(self.user,
            authorization_starts_at=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat())}
        with self.assertRaisesRegex(ValueError, "尚未生效"):
            self.service.authorize_operation(session, "flash")
        self.service.api.heartbeat.return_value = {"user": dict(self.user, deleted_at=self.end)}
        with self.assertRaisesRegex(ValueError, "已中止"):
            self.service.authorize_operation(session, "flash")

    def test_online_network_failure_does_not_fallback_to_offline(self):
        """在线复核失败必须向用户报告，不能偷偷借用本机离线许可证。"""
        session = self.online()
        self.service.api.heartbeat.side_effect = CloudServerError("请检查网络")
        with self.assertRaisesRegex(CloudServerError, "检查网络"):
            self.service.authorize_operation(session, "flash")

    def test_session_revoked_while_online_check_is_pending_cannot_start(self):
        """网络复核期间已退出的会话，即使迟到响应仍是 ACTIVE，也不得开始写入。"""
        session = self.online()

        def late_result(*args, **kwargs):
            """精确模拟 GUI 收到撤销通知后网络请求才返回的竞争场景。"""
            self.service.revoke_session(session)
            return {"user": self.user}

        self.service.api.heartbeat.side_effect = late_result
        with self.assertRaisesRegex(ValueError, "已退出"):
            self.service.authorize_operation(session, "flash")

    def test_logout_revokes_session_and_unknown_server_role_fails_closed(self):
        """未知角色不默认授予设备权限，退出后的对象也不能复用。"""
        session = self.online()
        self.service.api.heartbeat.return_value = {"user": dict(self.user, role="WEB_ADMIN")}
        with self.assertRaisesRegex(ValueError, "权限无效"):
            self.service.authorize_operation(session, "flash")
        self.service.api.logout = Mock()
        self.service.logout(session)
        with self.assertRaisesRegex(ValueError, "会话无效"):
            self.service.authorize_operation(session, "flash")


if __name__ == "__main__":
    unittest.main()
