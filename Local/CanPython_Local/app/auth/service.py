"""本地账号登录及“申请文件→管理员签名→导入授权”业务层。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass, field
import threading
from datetime import datetime, timezone
from pathlib import Path

from .crypto import (
    AUTHORIZATION_FORMAT,
    REQUEST_FORMAT,
    machine_public_id,
    payload_digest,
    verify_authorization,
)
from .input_limits import MAX_AUTHORIZATION_FILE_BYTES, read_authorization_limited
from .store import LocalAuthStore
from .account_grant import FORMAT as ACCOUNT_FORMAT, install_account_grant
from .signed_account import validated_account, restore_legacy_grant, signed_payload, validate_active_grant
from .operation_auth import make_session, authorize_operation
from ..security.authorization_time import parse_instant


PASSWORD_ITERATIONS = 310_000


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_text(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_utc(text: str) -> datetime:
    """旧业务时间入口委托严格解析，不让缺少时区的导入文件绕过边界。"""
    return parse_instant(text)


def password_record(password: str) -> dict[str, object]:
    if not password:
        raise ValueError("密码不能为空")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )
    return {
        "algorithm": "PBKDF2-HMAC-SHA256",
        "iterations": PASSWORD_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "hash": base64.b64encode(derived).decode("ascii"),
    }


def verify_password(password: str, salt_text: str, hash_text: str, iterations: int) -> bool:
    salt = base64.b64decode(salt_text)
    expected = base64.b64decode(hash_text)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


@dataclass(frozen=True)
class AuthSession:
    username: str
    display_name: str
    machine_id: str
    role: str
    authorization_end_utc: str
    account_id: str = ""
    session_token: str = field(default="", repr=False)


class LocalAuthorizationService:
    """对GUI提供稳定接口；界面不直接读写账号数据库或解析签名。"""

    def __init__(self, store: LocalAuthStore | None = None) -> None:
        self.store = store or LocalAuthStore()
        self.machine_id = machine_public_id()
        self._sessions = {}
        self._session_lock = threading.RLock()

    @staticmethod
    def _normalize_username(username: str) -> str:
        value = username.strip()
        if not value:
            raise ValueError("账号不能为空")
        if len(value) > 64:
            raise ValueError("账号长度不能超过64个字符")
        return value

    def create_request(
        self, action: str, username: str, output_path: str | Path,
        password: str = "", display_name: str = "", *, portable: bool = True,
    ) -> Path:
        action = action.upper()
        if action not in ("REGISTER", "RESET_PASSWORD", "LOGIN", "EXTEND_LICENSE"):
            raise ValueError("不支持的授权申请类型")
        username = self._normalize_username(username)
        user = self.store.user(username)
        if action == "REGISTER" and user is not None:
            raise ValueError("该账号已经注册")
        if action in ("RESET_PASSWORD", "LOGIN", "EXTEND_LICENSE") and user is None:
            raise ValueError("本机不存在该账号")
        if user is not None:
            validated_account(user, self.machine_id, check_time=False)

        request: dict[str, object] = {
            "format": REQUEST_FORMAT,
            "request_id": str(uuid.uuid4()),
            "action": action,
            "username": username,
            "machine_id": self.machine_id,
            "created_at_utc": utc_text(),
            "nonce": secrets.token_hex(16),
        }
        if action == "REGISTER":
            request["display_name"] = display_name.strip()
        if action in ("REGISTER", "RESET_PASSWORD"):
            request["password"] = password_record(password)
        if user is not None:
            # 已存在账号的操作携带当前授权边界，管理员签发重置/登录时不得
            # 顺便改变期限；只有EXTEND_LICENSE可以延长到期时间。
            request.update({
                "current_role": user["role"] or "USER",
                "current_registered_at_bjt": user["registered_at_bjt"] or "",
                "current_authorization_days": user["authorization_days"] or 0,
                "current_authorization_start_utc": user["authorization_start_utc"] or "",
                "current_authorization_end_utc": user["authorization_end_utc"] or "",
                "current_authorization_start_bjt": user["authorization_start_bjt"] or "",
                "current_authorization_end_bjt": user["authorization_end_bjt"] or "",
            })

        if portable:
            request.pop("machine_id")
            request["authorization_scope"] = "ACCOUNT"
            if user is not None:
                request["current_authorization_json"] = user["grant_authorization_json"] or user["authorization_json"]
                request["credential_authorization_json"] = user["authorization_json"]
                request["account_created_at_utc"] = user["created_at_utc"]
        digest = payload_digest(request)
        self.store.save_pending(request, digest)
        path = Path(output_path)
        path.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def _validate_stored_account_authorization(self, row) -> None:
        """登录入口调用统一签名边界，角色和期限不再独立信任数据库字段。"""
        validated_account(row, self.machine_id)

    def login(self, username: str, password: str) -> AuthSession:
        username = self._normalize_username(username)
        row = self.store.user(username)
        if row is None:
            raise ValueError("账号或密码错误")
        self._validate_stored_account_authorization(row)
        if not verify_password(
            password, row["password_salt"], row["password_hash"],
            row["password_iterations"],
        ):
            raise ValueError("账号或密码错误")
        now = utc_text()
        self.store.mark_login(row["username"], now)
        return make_session(self, row, AuthSession)

    def authorization_summary(self, username: str) -> dict[str, str]:
        """供延期页面和用户中心读取当前本地授权，不暴露密码摘要。"""
        row = self.store.user(self._normalize_username(username))
        if row is None:
            raise ValueError("本机不存在该账号")
        validated_account(row, self.machine_id, check_time=False)
        return {
            "username": row["username"],
            "display_name": row["display_name"] or "",
            "role": row["role"] or "USER",
            "authorization_end_utc": row["authorization_end_utc"] or "",
        }

    def import_authorization(self, path: str | Path) -> tuple[str, AuthSession | None]:
        # stat仅作早期判断；实际读取有界（上限+1字节），覆盖检查后文件增长的窗口。
        if Path(path).stat().st_size > MAX_AUTHORIZATION_FILE_BYTES:
            raise ValueError("授权文件过大")
        document = json.loads(read_authorization_limited(path))
        if not isinstance(document, dict):
            raise ValueError("不是有效的CAN上位机授权文件")
        if document.get("format") == ACCOUNT_FORMAT:
            return install_account_grant(self, document)
        payload = document.get("payload")
        if document.get("format") != AUTHORIZATION_FORMAT or not isinstance(payload, dict):
            raise ValueError("不是有效的CAN上位机授权文件")
        verify_authorization(payload, str(document.get("signature", "")))
        authorization_id = str(payload.get("authorization_id", ""))
        request = payload.get("request")
        if not authorization_id or not isinstance(request, dict):
            raise ValueError("授权文件字段不完整")
        current_account = self.store.user(str(request.get("username", "")))
        if current_account and json.loads(current_account["authorization_json"]).get("format") == ACCOUNT_FORMAT:
            raise ValueError("账号已使用新版共享授权，不能再导入旧版机器授权，请使用最新账号授权文件")
        if request.get("format") != REQUEST_FORMAT:
            raise ValueError("授权文件中的申请版本不兼容")
        if payload.get("role") not in ("USER", "ADMIN"):
            raise ValueError("授权文件中的账号类型无效")
        for field in (
            "authorized_at_utc", "authorization_days",
            "authorization_start_utc", "authorization_end_utc",
            "registered_at_bjt", "authorized_at_bjt",
            "authorization_start_bjt", "authorization_end_bjt",
        ):
            if field not in payload:
                raise ValueError("授权文件缺少账号授权期限")
        signed_payload(json.dumps(document, ensure_ascii=False), str(request.get("username", "")),
                       self.machine_id)
        if self.store.authorization_used(authorization_id):
            if restore_legacy_grant(self.store, json.dumps(document, ensure_ascii=False),
                                    payload, self.machine_id):
                return "RESTORE_AUTHORIZATION", None
            raise ValueError("该授权文件已经使用过")

        # 恢复已消费且与现有权限完全一致的证据不产生新授权；新导入仍遵守旧可导入期限。
        import_deadline = payload.get("expires_at_utc")
        if "expires_at_utc" in payload and utc_now() >= parse_utc(import_deadline):
            raise ValueError("授权文件已经超过原签发版本规定的可导入期限")

        pending = self.store.pending(str(request.get("request_id", "")))
        if pending is None or request.get("machine_id") != self.machine_id:
            from .legacy_grant import install_legacy_shared
            return install_legacy_shared(self, document)
        if pending["request_digest"] != payload_digest(request):
            raise ValueError("授权文件与本机申请内容不一致")

        now = utc_text()
        action = str(request["action"])
        if action in ("REGISTER", "LOGIN"):
            # 自动登录前先校验，拒绝时不消费申请、不落下不可用的半次注册。
            validate_active_grant(payload, now=utc_now())
        if action == "LOGIN":
            current = self.store.user(str(request["username"]))
            if current is None:
                raise ValueError("账号授权已经到期，请先办理延长授权")
            validated_account(current, self.machine_id)

        self.store.apply_authorization(
            authorization_id, request,
            json.dumps(document, ensure_ascii=False), payload, now,
        )
        if action in ("REGISTER", "LOGIN"):
            row = self.store.user(str(request["username"]))
            if row is None:
                raise ValueError("授权账号写入失败")
            self.store.mark_login(row["username"], now)
            return action, make_session(self, row, AuthSession)
        return action, None

    def authorize_operation(self, session, operation):
        """GUI 的后台任务调用统一复核层，不从界面按钮推断权限。"""
        authorize_operation(self, session, operation)

    def revoke_session(self, session):
        """退出登录立即撤销内存会话；不会删除许可证或影响其他账号。"""
        with self._session_lock:
            self._sessions.pop(getattr(session, "session_token", ""), None)

    def close(self) -> None:
        self._sessions.clear()
        self.store.close()
