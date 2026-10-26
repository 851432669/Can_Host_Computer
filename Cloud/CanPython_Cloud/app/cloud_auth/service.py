"""云端注册、领取、在线登录和离线登录统一门面。"""

import base64
import platform
import threading
from pathlib import Path

from .api_client import CloudAccountApi, CloudServerError, CloudServerOfflineError
from .input_limits import read_license_limited
from .license_service import CloudLicenseService
from .models import CloudAuthSession, PendingRegistration
from .server_config import cloud_server_url
from .operation_auth import register_session, authorize_operation, validate_online_user


class RegistrationRejectedError(ValueError):
    """注册被管理员拒绝；GUI据此清理旧提示并引导用户重新注册。"""


class CloudAuthorizationLostError(ValueError):
    """云端确认账号过期、中止或登录会话不可恢复。"""


class CloudAuthenticationService:
    """集中实现 CloudAuthentication 相关业务规则与流程。"""
    def __init__(self, server_url: str | None = None, data_dir: Path | None = None):
        """初始化 CloudAuthenticationService，保存依赖并建立默认状态。"""
        self.api = CloudAccountApi(server_url or cloud_server_url())
        self.licenses = CloudLicenseService(data_dir)
        self._operation_sessions = {}
        self._operation_lock = threading.RLock()

    @property
    def machine_id(self) -> str:
        """计算用于离线许可证绑定的本机唯一标识。"""
        return self.licenses.keys.machine_id

    def apply_registration(self, username: str, display_name: str, password: str) -> PendingRegistration:
        """提交注册资料并保存待审核申请信息。"""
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
        """校验check and claim相关数据或处理结果。"""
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
        self.licenses.apply_authorization_state(result["authorization_state"])
        installed_path = self.licenses.install(blob)
        self.licenses.store.clear_pending()
        return {
            **status, **result, "installed": True,
            "installed_path": str(installed_path),
        }

    def online_login(self, username: str, password: str) -> CloudAuthSession:
        """通过服务器校验账号密码并建立在线会话。"""
        if not username.strip() or not password:
            raise ValueError("请检查账号和密码是否输入正确")
        try:
            result = self.api.login(username, password, self.machine_id)
        except CloudServerError as exc:
            if exc.code in {"AUTHORIZATION_EXPIRED", "USER_NOT_ACTIVE"}:
                state = exc.response.get("authorization_state")
                if state:
                    self.licenses.apply_authorization_state(state)
            raise
        user = result.get("user")
        role = validate_online_user(user, username.strip())
        if not isinstance(result.get("access_token"), str) or not result["access_token"]:
            raise ValueError("服务器返回的登录凭据无效，请重新登录")
        # 管理员调整授权后，下一次成功在线登录自动安装新版许可证。
        if result.get("authorization_state"):
            self.licenses.apply_authorization_state(result["authorization_state"])
        if result.get("license_base64"):
            self.licenses.install_if_changed(
                base64.b64decode(result["license_base64"], validate=True)
            )
        session = CloudAuthSession(
            username=user["username"], display_name=user["display_name"],
            role=role,
            machine_id=self.machine_id,
            authorization_end_utc=str(user.get("authorization_expires_at") or ""),
            login_mode="ONLINE", access_token=result["access_token"],
            refresh_token=result.get("refresh_token"),
            server_url=self.api.server_url,
            user_id=str(user.get("public_id") or ""),
        )
        return register_session(self, session)

    def offline_login(
        self, username: str, password: str, path: Path | None = None
    ) -> CloudAuthSession:
        """校验账号、密码、本机标识和离线许可证。"""
        session = self.licenses.offline_login(username, password, path)
        session.server_url = self.api.server_url
        # 二次读取与首次读取同样有界，防止两次读取之间文件被替换成超大内容。
        blob = read_license_limited(path) if path else self.licenses.store.read_license(username)
        payload = self.licenses._decode(blob)
        return register_session(self, session, payload["offline_password_hash"])

    @staticmethod
    def _online_token(session: CloudAuthSession) -> str:
        """工单属于云端能力，离线许可证会话不允许访问。"""
        if session.login_mode != "ONLINE" or not session.access_token:
            raise ValueError("问题反馈和消息中心需要在线登录")
        return session.access_token

    def create_ticket(self, session: CloudAuthSession, payload: dict) -> dict:
        """创建一条用户问题反馈工单。"""
        return self.api.create_ticket(payload, self._online_token(session))

    def tickets(self, session: CloudAuthSession, page: int = 1) -> dict:
        """处理tickets对应的业务流程。"""
        try:
            return self.api.tickets(self._online_token(session), page)
        except CloudServerError as exc:
            # 兼容服务器尚未升级工单接口的过渡阶段，不显示英文Not Found。
            if exc.status == 404:
                return {"items": [], "total": 0, "page": page, "page_size": 20}
            raise

    def ticket_detail(self, session: CloudAuthSession, ticket_id: str) -> dict:
        """处理ticket detail对应的业务流程。"""
        return self.api.ticket_detail(ticket_id, self._online_token(session))

    def ticket_unread_count(self, session: CloudAuthSession) -> int:
        """处理ticket unread count对应的业务流程。"""
        return self.api.ticket_unread_count(self._online_token(session))

    def heartbeat(self, session: CloudAuthSession) -> CloudAuthSession:
        """续报在线状态，并同步授权期限、角色和服务器签发的最新许可证。"""
        if session.login_mode != "ONLINE" or not session.access_token:
            return session
        try:
            result = self.api.heartbeat(session.access_token)
        except CloudServerError as exc:
            if exc.code in {"AUTHORIZATION_EXPIRED", "USER_NOT_ACTIVE"}:
                self._invalidate_local_authorization(
                    session.username, str(exc),
                    exc.response.get("authorization_state"),
                )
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
                self._invalidate_local_authorization(session.username, message)
            session.access_token = refreshed["access_token"]
            session.refresh_token = refreshed["refresh_token"]
            result = self.api.heartbeat(session.access_token)
        self._apply_server_snapshot(session, result)
        # 心跳本来就在后台线程中执行，在此顺带读取未读数，不阻塞Qt界面。
        try:
            session.unread_ticket_count = self.api.ticket_unread_count(
                session.access_token
            )
        except Exception:
            pass
        return session

    def _invalidate_local_authorization(
        self, username: str, message: str, state: dict | None = None,
    ) -> None:
        """保存服务器撤销状态但保留许可证，不影响本机其他账号。"""
        del username  # 账号包含在服务器签名状态中，不能信任调用方覆盖。
        if state:
            self.licenses.apply_authorization_state(state)
        raise CloudAuthorizationLostError(message)

    def _apply_server_snapshot(self, session: CloudAuthSession, result: dict) -> None:
        """把心跳快照更新到内存会话和本机许可证。"""
        user = result.get("user") or {}
        if user:
            role = validate_online_user(user, session.username, session.user_id or None)
            session.display_name = str(user.get("display_name") or "")
            session.role = role
            session.authorization_end_utc = str(
                user.get("authorization_expires_at") or ""
            )
        if result.get("authorization_state"):
            self.licenses.apply_authorization_state(
                result["authorization_state"]
            )
        if result.get("license_base64"):
            self.licenses.install_if_changed(
                base64.b64decode(result["license_base64"], validate=True)
            )

    def logout(self, session: CloudAuthSession) -> None:
        """主动退出时立即通知服务器，使管理网页尽快显示OFFLINE。"""
        with self._operation_lock:
            self._operation_sessions.pop(id(session), None)
        if session.login_mode == "ONLINE" and session.access_token:
            self.api.logout(session.access_token)

    def apply_password_reset(self, username: str):
        """提交密码重置申请并等待管理员审核。"""
        result = self.api.apply_password_reset(username, self.machine_id)
        return self.licenses.store.save_pending_password_reset(
            result["application_id"], result["claim_token"], self.machine_id
        )

    def password_reset_status(self) -> dict:
        """查询密码重置申请的审核状态。"""
        pending = self.licenses.store.pending_password_reset()
        if not pending:
            raise ValueError("本机没有等待审核的密码重置申请")
        return self.api.password_reset_status(
            pending.application_id, pending.claim_token, pending.machine_id
        )

    def complete_password_reset(self, new_password: str) -> dict:
        """审核通过后提交并保存新密码。"""
        pending = self.licenses.store.pending_password_reset()
        if not pending:
            raise ValueError("本机没有等待完成的密码重置申请")
        result = self.api.complete_password_reset(
            pending.application_id, pending.claim_token,
            pending.machine_id, new_password,
        )
        if result.get("authorization_state"):
            self.licenses.apply_authorization_state(
                result["authorization_state"]
            )
        if result.get("license_base64"):
            installed_path = self.licenses.install(
                base64.b64decode(result["license_base64"], validate=True)
            )
            result["installed_path"] = str(installed_path)
        self.licenses.store.clear_pending_password_reset()
        return result

    def authorize_operation(self, session, operation):
        """设备任务的统一权限出口，实际网络或解密工作由后台线程执行。"""
        authorize_operation(self, session, operation)

    def revoke_session(self, session):
        """立即注销本机内存授权，不发送网络请求，不更改许可证。"""
        with self._operation_lock:
            self._operation_sessions.pop(id(session), None)

    def close(self) -> None:
        """统一生命周期出口；当前HTTP客户端无长连接，方法保持幂等。"""
        # GUI只依赖这个稳定接口。以后若改为连接池，可在此处集中释放资源。
        self._operation_sessions.clear()
        self.licenses.close()
