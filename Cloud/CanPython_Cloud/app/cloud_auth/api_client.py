"""云端账号 API 客户端；GUI 不直接处理 HTTP、Token 或错误响应。"""

import base64
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .connectivity import internet_is_available
from .server_config import cloud_server_url


class CloudServerError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None, code: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code


class CloudServerOfflineError(CloudServerError):
    """服务器无法建立连接，或网关/服务端暂时不可用。"""


class CloudAccountApi:
    def __init__(self, server_url: str | None = None):
        self.server_url = (server_url or cloud_server_url()).rstrip("/")

    def _request(
        self, path: str, payload: dict, access_token: str | None = None,
        timeout_seconds: float = 15,
    ) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        request = Request(
            f"{self.server_url}/api/v1{path}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout_seconds) as response:
                body = response.read()
                return json.loads(body.decode("utf-8")) if body else {}
        except HTTPError as exc:
            # 5xx 表示云端服务或反向代理不可用，不应误报为账号、密码错误。
            if 500 <= exc.code <= 599:
                raise CloudServerOfflineError("服务器下线") from exc
            body = exc.read().decode("utf-8", errors="replace")
            code = ""
            try:
                data = json.loads(body)
                code = str(data.get("code") or "")
                body = data.get("message") or data.get("detail") or body
                # FastAPI参数校验错误是列表，不把内部结构直接展示给普通用户。
                if isinstance(body, list):
                    body = "输入内容不完整或格式不正确"
            except json.JSONDecodeError:
                pass
            raise CloudServerError(str(body), status=exc.code, code=code) from exc
        except (URLError, TimeoutError, OSError) as exc:
            # API连接失败后再判断公网是否可用，从而区分用户断网和服务端下线。
            message = "服务器下线" if internet_is_available() else "请检查网络"
            raise CloudServerOfflineError(message) from exc

    def register(self, payload: dict) -> dict:
        return self._request("/registration/apply", payload)

    def registration_status(self, application_id: str, claim_token: str, machine_id: str) -> dict:
        return self._request(
            f"/registration/{application_id}/status",
            {"claim_token": claim_token, "machine_id": machine_id},
        )

    def claim_license(self, application_id: str, claim_token: str, machine_id: str) -> tuple[bytes, dict]:
        result = self._request(
            f"/registration/{application_id}/claim",
            {"claim_token": claim_token, "machine_id": machine_id},
        )
        return base64.b64decode(result["license_base64"], validate=True), result

    def login(self, username: str, password: str, machine_id: str) -> dict:
        try:
            return self._request(
                "/auth/login",
                {"username": username, "password": password, "machine_public_id": machine_id},
            )
        except CloudServerOfflineError:
            raise
        except CloudServerError as exc:
            # 登录接口不向用户暴露认证细节，也避免泄露账号是否存在。
            if exc.code == "AUTHORIZATION_EXPIRED":
                raise CloudServerError(
                    "账号授权到期", status=exc.status, code=exc.code
                ) from exc
            if exc.code == "USER_NOT_ACTIVE":
                raise CloudServerError(
                    "账号当前不可登录", status=exc.status, code=exc.code
                ) from exc
            raise CloudServerError("请检查账号和密码是否输入正确") from exc

    def upload_flash_record(self, payload: dict, access_token: str) -> dict:
        """上传一条本地烧录快照；服务端按 event_id 自动去重。"""
        # 后台补传采用较短超时，服务器离线时快速退回本地队列等待下一轮。
        return self._request(
            "/flash-records", payload, access_token, timeout_seconds=5
        )

    def apply_password_reset(self, username: str, machine_id: str) -> dict:
        return self._request(
            "/password-reset/apply", {"username": username, "machine_id": machine_id}
        )

    def password_reset_status(
        self, application_id: str, claim_token: str, machine_id: str
    ) -> dict:
        return self._request(
            f"/password-reset/{application_id}/status",
            {"claim_token": claim_token, "machine_id": machine_id},
        )

    def complete_password_reset(
        self, application_id: str, claim_token: str,
        machine_id: str, new_password: str,
    ) -> dict:
        return self._request(
            f"/password-reset/{application_id}/complete",
            {"claim_token": claim_token, "machine_id": machine_id,
             "new_password": new_password},
        )

    def heartbeat(self, access_token: str) -> dict:
        return self._request("/auth/heartbeat", {}, access_token)

    def refresh(self, refresh_token: str) -> dict:
        return self._request("/auth/refresh", {"refresh_token": refresh_token})

    def logout(self, access_token: str) -> None:
        self._request("/auth/logout", {}, access_token)
