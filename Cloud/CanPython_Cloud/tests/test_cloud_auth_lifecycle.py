"""Cloud认证门面的生命周期接口回归测试。"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.cloud_auth.models import PendingRegistration
from app.cloud_auth.service import (
    CloudAuthenticationService, CloudAuthorizationLostError,
    RegistrationRejectedError,
)
from app.cloud_auth.api_client import CloudServerError
from app.cloud_auth.models import CloudAuthSession


class CloudAuthLifecycleTests(unittest.TestCase):
    def test_close_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            service.close()
            service.close()

    def test_password_reset_pending_data_is_persistent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            pending = service.licenses.store.save_pending_password_reset(
                "reset-1", "token-1", service.machine_id
            )
            restored = service.licenses.store.pending_password_reset()
            self.assertEqual(restored.application_id, pending.application_id)

    def test_rejected_registration_clears_old_pending_claim(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            service.licenses.store.save_pending(PendingRegistration(
                "application-1", "claim-token", service.machine_id
            ))
            service.api.registration_status = lambda *_args: {
                "status": "REJECTED", "rejection_reason": "资料不完整"
            }
            with self.assertRaisesRegex(RegistrationRejectedError, "资料不完整"):
                service.check_and_claim()
            self.assertIsNone(service.licenses.store.pending())

    def test_download_without_registration_has_clear_message(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            with self.assertRaisesRegex(ValueError, "^请先注册账号$"):
                service.check_and_claim()

    def test_heartbeat_updates_authorization_end(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            end = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
            service.api.heartbeat = lambda _token: {
                "user": {
                    "username": "tester", "display_name": "测试用户", "role": "USER",
                    "authorization_expires_at": end,
                },
                "license_base64": None,
            }
            session = CloudAuthSession(
                "tester", "旧名称", "USER", service.machine_id,
                "2026-08-20T00:00:00Z", "ONLINE", access_token="token",
            )
            service.heartbeat(session)
            self.assertEqual(session.display_name, "测试用户")
            self.assertEqual(
                session.authorization_end_utc, end
            )

    def test_revoked_session_keeps_local_license(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            account_license = service.licenses.store.license_path_for("tester")
            account_license.write_bytes(b"old-license")
            service.api.heartbeat = lambda _token: (_ for _ in ()).throw(
                CloudServerError("登录会话已失效", status=401)
            )
            service.api.refresh = lambda _token: (_ for _ in ()).throw(
                CloudServerError("刷新令牌无效", status=401, code="INVALID_REFRESH")
            )
            session = CloudAuthSession(
                "tester", "测试用户", "USER", service.machine_id,
                "2026-09-01T00:00:00Z", "ONLINE",
                access_token="access", refresh_token="refresh",
            )
            with self.assertRaisesRegex(
                CloudAuthorizationLostError, "账号授权已中止"
            ):
                service.heartbeat(session)
            self.assertTrue(account_license.exists())


if __name__ == "__main__":
    unittest.main()
