"""升级服务器 HTTP 客户端。

账号认证、目录读取和烧录追溯记录全部集中在这里；CAN 和 GUI 不直接拼接
服务器 URL，也不保存账号密码到本地配置。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from ..domain.protocol import ServerApiError


class UpgradeServerClient:
    """服务器账号、产品目录和烧录记录接口。"""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.access_token = ""
        self.refresh_token = ""

    def _request(self, method: str, path: str, payload: dict | None = None,
                 authenticated: bool = True, allow_refresh: bool = True,
                 timeout: float = 5.0) -> object:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if authenticated:
            if not self.access_token:
                raise ServerApiError("尚未登录升级服务器")
            headers["Authorization"] = f"Bearer {self.access_token}"
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if (exc.code == 401 and authenticated and allow_refresh and
                    self.refresh_token):
                self._refresh_access_token()
                return self._request(method, path, payload, authenticated, False, timeout)
            if exc.code >= 500:
                raise ServerApiError("服务器断开连接（服务异常或数据库不可用）") from exc
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("detail", str(exc))
            except Exception:
                detail = str(exc)
            raise ServerApiError(f"服务器返回HTTP {exc.code}：{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServerApiError(f"无法连接升级服务器：{exc}") from exc
        try:
            return json.loads(body.decode("utf-8")) if body else None
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ServerApiError("服务器返回了无效JSON") from exc

    def _refresh_access_token(self) -> None:
        reply = self._request("POST", "/api/auth/refresh",
                              {"refresh_token": self.refresh_token},
                              authenticated=False, allow_refresh=False)
        if not isinstance(reply, dict):
            self.logout()
            raise ServerApiError("刷新Token响应格式错误")
        self.access_token = str(reply.get("access_token", ""))
        self.refresh_token = str(reply.get("refresh_token", ""))
        if not self.access_token or not self.refresh_token:
            self.logout()
            raise ServerApiError("登录已过期，请重新登录")

    def login(self, username: str, password: str) -> None:
        reply = self._request("POST", "/api/auth/login", {
            "username": username, "password": password,
            "machine_public_id": None,
        }, authenticated=False)
        if not isinstance(reply, dict):
            raise ServerApiError("登录响应格式错误")
        self.access_token = str(reply.get("access_token", ""))
        self.refresh_token = str(reply.get("refresh_token", ""))
        if not self.access_token or not self.refresh_token:
            self.logout()
            raise ServerApiError("登录响应缺少Token")

    def check_health(self) -> None:
        reply = self._request("GET", "/health", authenticated=False)
        if not isinstance(reply, dict) or reply.get("status") != "ok":
            raise ServerApiError("升级服务器健康检查失败")

    def request_auth_code(self, purpose: str, email: str,
                          username: str | None = None) -> str | None:
        reply = self._request("POST", "/api/auth/code", {
            "purpose": purpose, "email": email, "username": username,
        }, authenticated=False, timeout=300.0 if purpose == "RESET" else 5.0)
        if not isinstance(reply, dict):
            raise ServerApiError("验证码响应格式错误")
        value = reply.get("development_code")
        return str(value) if value else None

    def register(self, username: str, email: str, display_name: str,
                 password: str, verification_code: str) -> None:
        self._request("POST", "/api/auth/register", {
            "username": username, "email": email, "display_name": display_name,
            "password": password, "verification_code": verification_code,
        }, authenticated=False)

    def reset_password(self, username: str, email: str, new_password: str,
                       verification_code: str) -> None:
        self._request("POST", "/api/auth/reset-password", {
            "username": username, "email": email, "new_password": new_password,
            "verification_code": verification_code,
        }, authenticated=False, timeout=300.0)

    def logout(self) -> None:
        self.access_token = ""
        self.refresh_token = ""

    def current_user(self) -> dict:
        value = self._request("GET", "/api/auth/me")
        if not isinstance(value, dict):
            raise ServerApiError("账号信息格式错误")
        return value

    def load_catalog(self) -> tuple[list[dict], list[dict], list[dict]]:
        values = [self._request("GET", path)
                  for path in ("/api/products", "/api/devices", "/api/firmware")]
        if not all(isinstance(item, list) for item in values):
            raise ServerApiError("产品、设备或固件列表格式错误")
        return values[0], values[1], values[2]

    def create_flash_record(self, payload: dict) -> str:
        reply = self._request("POST", "/api/flash-records", payload)
        if not isinstance(reply, dict) or not reply.get("public_id"):
            raise ServerApiError("服务器未返回有效的烧录记录编号")
        return str(reply["public_id"])

    def finish_flash_record(self, public_id: str, payload: dict) -> None:
        reply = self._request("POST", f"/api/flash-records/{public_id}/finish", payload)
        if not isinstance(reply, dict) or reply.get("public_id") != public_id:
            raise ServerApiError("服务器未确认烧录记录结果")

