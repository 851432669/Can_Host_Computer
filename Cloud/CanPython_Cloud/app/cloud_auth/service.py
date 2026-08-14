"""云端注册、领取、在线登录和离线登录统一门面。"""

import base64
import platform
from pathlib import Path

from .api_client import CloudAccountApi, CloudServerError, CloudServerOfflineError
from .license_service import CloudLicenseService
from .models import CloudAuthSession, PendingRegistration
from .server_config import cloud_server_url


class RegistrationRejectedError(ValueError):
    """注册被管理员拒绝；GUI据此清理旧提示并引导用户重新注册。"""


class CloudAuthorizationLostError(ValueError):
    """云端确认账号过期、中止或登录会话不可恢复。"""


class CloudAuthenticationService:
    def __init__(self, server_url: str | None = None, data_dir: Path | None = None):
        self.api = CloudAccountApi(server_url or cloud_server_url())
        self.licenses = CloudLicenseService(data_dir)

    @property
    def machine_id(self) -> str:
        return self.licenses.keys.machine_id

    def apply_registration(self, username: str, display_name: str, password: str) -> PendingRegistration:
        result = self.api.register({
            "username": username,
            "display_name": display_name,
            "password": password,
            "machine_id": self.machine_id,
            "machine_name": platform.node() or "Windows PC",
            "machine_public_key_pem": self.licenses.keys.public_key_pem(),
        })
        pending = PendingRegistration(
            application_id=result["application_id"],
            claim_token=result["claim_token"],
            machine_id=self.machine_id,
        )
        self.licenses.store.save_pending(pending)
        return pending

    def check_and_claim(self) -> dict:
        pending = self.licenses.store.pending()
        if not pending:
            raise ValueError("请先注册账号")
        status = self.api.registration_status(
            pending.application_id, pending.claim_token, pending.machine_id
        )
        if status["status"] == "REJECTED":
            self.licenses.store.clear_pending()
            raise RegistrationRejectedError(
                f"注册申请未通过：{status.get('rejection_reason') or '管理员未填写原因'}"
            )
        if not status.get("license_ready"):
            return status
        blob, result = self.api.claim_license(
            pending.application_id, pending.claim_token, pending.machine_id
        )
        installed_path = self.licenses.install(blob)
        self.licenses.store.clear_pending()
        return {
            **status, **result, "installed": True,
            "installed_path": str(installed_path),
        }

    def online_login(self, username: str, password: str) -> CloudAuthSession:
        if not username.strip() or not password:
            raise ValueError("请检查账号和密码是否输入正确")
        try:
            result = self.api.login(username, password, self.machine_id)
        except CloudServerError as exc:
            if exc.code in {"AUTHORIZATION_EXPIRED", "USER_NOT_ACTIVE"}:
                self.licenses.store.remove_license()
            raise
        user = result["user"]
        # 管理员调整授权后，下一次成功在线登录自动安装新版许可证。
        if result.get("license_base64"):
            self.licenses.install_if_changed(
                base64.b64decode(result["license_base64"], validate=True)
            )
        return CloudAuthSession(
            username=user["username"], display_name=user["display_name"],
            role="ADMIN" if user["role"] == "DEVICE_ADMIN" else "USER",
            machine_id=self.machine_id,
            authorization_end_utc=str(user.get("authorization_expires_at") or ""),
            login_mode="ONLINE", access_token=result["access_token"],
            refresh_token=result.get("refresh_token"),
            server_url=self.api.server_url,
        )

    def offline_login(
        self, username: str, password: str, path: Path | None = None
    ) -> CloudAuthSession:
        return self.licenses.offline_login(username, password, path)

    def heartbeat(self, session: CloudAuthSession) -> CloudAuthSession:
        """续报在线状态，并同步授权期限、角色和服务器签发的最新许可证。"""
        if session.login_mode != "ONLINE" or not session.access_token:
            return session
        try:
            result = self.api.heartbeat(session.access_token)
        except CloudServerError as exc:
            if exc.code in {"AUTHORIZATION_EXPIRED", "USER_NOT_ACTIVE"}:
                self._invalidate_local_authorization(str(exc))
            if exc.status != 401 or not session.refresh_token:
                raise
            try:
                refreshed = self.api.refresh(session.refresh_token)
            except CloudServerError as refresh_error:
                if isinstance(refresh_error, CloudServerOfflineError):
                    raise
                if refresh_error.status not in {401, 403}:
                    raise
                message = (
                    "账号授权到期"
                    if refresh_error.code == "AUTHORIZATION_EXPIRED"
                    else "账号授权已中止"
                )
                self._invalidate_local_authorization(message)
            session.access_token = refreshed["access_token"]
            session.refresh_token = refreshed["refresh_token"]
            result = self.api.heartbeat(session.access_token)
        self._apply_server_snapshot(session, result)
        return session

    def _invalidate_local_authorization(self, message: str) -> None:
        self.licenses.store.remove_license()
        raise CloudAuthorizationLostError(message)

    def _apply_server_snapshot(self, session: CloudAuthSession, result: dict) -> None:
        """把心跳快照更新到内存会话和本机许可证。"""
        user = result.get("user") or {}
        if user:
            session.display_name = str(user.get("display_name") or "")
            session.role = "ADMIN" if user.get("role") == "DEVICE_ADMIN" else "USER"
            session.authorization_end_utc = str(
                user.get("authorization_expires_at") or ""
            )
        if result.get("license_base64"):
            self.licenses.install_if_changed(
                base64.b64decode(result["license_base64"], validate=True)
            )

    def logout(self, session: CloudAuthSession) -> None:
        """主动退出时立即通知服务器，使管理网页尽快显示OFFLINE。"""
        if session.login_mode == "ONLINE" and session.access_token:
            self.api.logout(session.access_token)

    def apply_password_reset(self, username: str):
        result = self.api.apply_password_reset(username, self.machine_id)
        return self.licenses.store.save_pending_password_reset(
            result["application_id"], result["claim_token"], self.machine_id
        )

    def password_reset_status(self) -> dict:
        pending = self.licenses.store.pending_password_reset()
        if not pending:
            raise ValueError("本机没有等待审核的密码重置申请")
        return self.api.password_reset_status(
            pending.application_id, pending.claim_token, pending.machine_id
        )

    def complete_password_reset(self, new_password: str) -> dict:
        pending = self.licenses.store.pending_password_reset()
        if not pending:
            raise ValueError("本机没有等待完成的密码重置申请")
        result = self.api.complete_password_reset(
            pending.application_id, pending.claim_token,
            pending.machine_id, new_password,
        )
        if result.get("license_base64"):
            self.licenses.install(
                base64.b64decode(result["license_base64"], validate=True)
            )
        self.licenses.store.clear_pending_password_reset()
        return result

    def close(self) -> None:
        """统一生命周期出口；当前HTTP客户端无长连接，方法保持幂等。"""
        # GUI只依赖这个稳定接口。以后若改为连接池，可在此处集中释放资源。
        return None
