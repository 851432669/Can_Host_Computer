"""云端签发 API 客户端，不依赖 GUI，后续可被 PyQt 页面复用。"""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class CloudApiError(RuntimeError):
    pass


class CloudApiClient:
    def __init__(self, server_url: str):
        self.server_url = server_url.rstrip("/")
        self.access_token: str | None = None

    def _request(self, method: str, path: str, body: dict | None = None):
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        request = Request(
            f"{self.server_url}/api/v1{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(detail)
                detail = payload.get("message") or payload.get("detail") or detail
            except json.JSONDecodeError:
                pass
            raise CloudApiError(f"服务器拒绝请求（{exc.code}）：{detail}") from exc
        except URLError as exc:
            raise CloudApiError(f"无法连接云服务器：{exc.reason}") from exc

    def login(self, username: str, password: str, *, require_admin: bool = True) -> dict:
        result = self._request(
            "POST", "/auth/login", {"username": username, "password": password}
        )
        if require_admin and result["user"]["role"] != "ADMIN":
            raise CloudApiError("当前账号不是管理员，不能执行签发")
        self.access_token = result["access_token"]
        return result["user"]

    def register_signing_key(self, name: str, public_key_pem: str) -> dict:
        return self._request(
            "POST",
            "/admin/authorizations/signing-keys",
            {"name": name, "public_key_pem": public_key_pem},
        )

    def pending_signatures(self) -> list[dict]:
        page = self._request(
            "GET", "/admin/authorizations?status=PENDING_SIGNATURE&page_size=100"
        )
        return page["items"]

    def review_authorization(self, request_id: str, decision: str) -> dict:
        """供工程师客户端联调使用；正式操作通常由管理网页发起。"""
        return self._request(
            "POST",
            f"/admin/authorizations/{request_id}/review",
            {"decision": decision, "comment": "CloudAuthAdmin 在线审核"},
        )

    def signing_payload(self, request_id: str) -> dict:
        return self._request(
            "GET", f"/admin/authorizations/{request_id}/signing-payload"
        )

    def submit_signature(self, request_id: str, key_id: str, signature: str) -> dict:
        return self._request(
            "POST",
            f"/admin/authorizations/{request_id}/signature",
            {"key_id": key_id, "signature_base64": signature},
        )
