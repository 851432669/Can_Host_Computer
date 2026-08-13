"""开发环境端到端验收：注册、审核、签名、验签激活和普通账号登录。"""

from __future__ import annotations

import json
import secrets
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen


CLOUD_ROOT = Path(__file__).resolve().parents[1]
ADMIN_ROOT = CLOUD_ROOT / "CloudAuthAdmin"
sys.path.insert(0, str(ADMIN_ROOT))

from cloud_client.api import CloudApiClient  # noqa: E402
from cloud_client.signer import LocalEd25519Signer  # noqa: E402
from cloud_client.workflow import OnlineSigningWorkflow  # noqa: E402


def read_env() -> dict[str, str]:
    values = {}
    for raw_line in (CLOUD_ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if raw_line and not raw_line.startswith("#") and "=" in raw_line:
            key, value = raw_line.split("=", 1)
            values[key] = value
    return values


def register_operator(server: str, username: str, password: str) -> None:
    payload = json.dumps(
        {
            "username": username,
            "display_name": "云端签发验收账号",
            "password": password,
            "authorization_days": 30,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = Request(
        f"{server}/api/v1/auth/register",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        result = json.loads(response.read().decode("utf-8"))
    if result["status"] != "PENDING_REVIEW":
        raise RuntimeError("新注册账号没有进入 PENDING_REVIEW")


def main() -> None:
    server = "http://127.0.0.1:8080"
    env = read_env()
    username = "acceptance_" + datetime.now().strftime("%m%d_%H%M%S")
    password = secrets.token_urlsafe(18)
    register_operator(server, username, password)

    api = CloudApiClient(server)
    api.login(env["BOOTSTRAP_ADMIN_USERNAME"], env["BOOTSTRAP_ADMIN_PASSWORD"])
    pending_review = api._request(
        "GET", "/admin/authorizations?status=PENDING_REVIEW&page_size=100"
    )["items"]
    request = next(item for item in pending_review if item["username"] == username)
    api.review_authorization(request["public_id"], "APPROVE")

    signer = LocalEd25519Signer(
        ADMIN_ROOT / "keys" / "admin_private_key.pem"
    )
    workflow = OnlineSigningWorkflow(api, signer)
    workflow.ensure_public_key_registered("CloudAuthAdmin 主签发密钥")
    result = workflow.sign_request(request["public_id"])
    if result["status"] != "ACTIVE":
        raise RuntimeError("验签后授权没有激活")

    operator_api = CloudApiClient(server)
    user = operator_api.login(username, password, require_admin=False)
    if user["status"] != "ACTIVE" or user["role"] != "OPERATOR":
        raise RuntimeError("普通账号激活后仍无法正确登录")
    print(f"在线签发全流程通过，验收账号：{username}")


if __name__ == "__main__":
    main()
