"""开发环境验收服务器自动审批签发与上位机双登录。"""

from __future__ import annotations

import json
import os
import secrets
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
CLIENT_ROOT = ROOT / "CanPython_Cloud"
sys.path.insert(0, str(CLIENT_ROOT))

from app.cloud_auth.api_client import CloudAccountApi  # noqa: E402
from app.cloud_auth.service import CloudAuthenticationService  # noqa: E402


def env_values() -> dict[str, str]:
    result = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            result[key] = value
    return result


def admin_request(path: str, payload: dict | None, token: str, method: str = "POST") -> dict:
    request = Request(
        f"http://127.0.0.1:8080/api/v1{path}",
        data=(json.dumps(payload).encode("utf-8") if payload is not None else None),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method=method,
    )
    with urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    values = env_values()
    admin_api = CloudAccountApi()
    admin = admin_api.login(
        os.environ.get("ACCEPTANCE_ADMIN_USERNAME", values["BOOTSTRAP_ADMIN_USERNAME"]),
        os.environ.get("ACCEPTANCE_ADMIN_PASSWORD", values["BOOTSTRAP_ADMIN_PASSWORD"]),
        "SERVER-ACCEPTANCE",
    )
    with tempfile.TemporaryDirectory() as folder:
        client = CloudAuthenticationService(data_dir=Path(folder))
        username = "license_" + datetime.now().strftime("%m%d_%H%M%S")
        password = secrets.token_urlsafe(18)
        pending = client.apply_registration(username, "许可证验收账号", password)
        rejected = False
        try:
            client.online_login(username, password)
        except Exception:
            rejected = True
        if not rejected:
            raise RuntimeError("未审批账号不应允许在线登录")
        start = datetime.now(timezone.utc) - timedelta(minutes=1)
        end = start + timedelta(days=30)
        admin_request(
            f"/admin/registrations/{pending.application_id}/decision",
            {
                "decision": "APPROVE",
                "role": "USER",
                "authorization_starts_at": start.isoformat(),
                "authorization_expires_at": end.isoformat(),
            },
            admin["access_token"],
        )
        rejected = False
        try:
            client.online_login(username, password)
        except Exception:
            rejected = True
        if not rejected:
            raise RuntimeError("许可证领取前不应允许在线登录")
        claim = client.check_and_claim()
        if not claim.get("installed"):
            raise RuntimeError("服务器批准后没有下载许可证")
        online = client.online_login(username, password)
        offline = client.offline_login(username, password)
        if online.username != offline.username or offline.login_mode != "OFFLINE":
            raise RuntimeError("在线与离线账号信息不一致")
        event_id = str(uuid.uuid4())
        flash_payload = {
            "event_id": event_id,
            "machine_public_id": client.machine_id,
            "device_uid": "00112233445566778899AABB",
            "can_adapter": "ACCEPTANCE-CAN",
            "can_channel": "CAN1",
            "can_bitrate": 125000,
            "hardware_info": {"test": True},
            "source_slot": "A", "target_slot": "B",
            "app_version_before": "1.0.0", "app_version_after": "1.0.1",
            "firmware_file_name": "acceptance.bin",
            "firmware_file_format": "BIN", "firmware_file_size": 1024,
            "firmware_sha256": "a" * 64, "key_id": "ACCEPTANCE",
            "status": "SUCCEEDED", "duration_seconds": 1.25,
            "started_at": start.isoformat(), "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        first = client.api.upload_flash_record(flash_payload, online.access_token)
        second = client.api.upload_flash_record(flash_payload, online.access_token)
        if first["public_id"] != second["public_id"]:
            raise RuntimeError("相同event_id补传产生了重复服务器记录")

        # 忘记密码必须由原绑定电脑申请，网页批准后才允许设置新密码。
        reset = client.apply_password_reset(username)
        reset_page = admin_request(
            "/admin/password-resets?status=PENDING_REVIEW&page=1&page_size=100",
            None, admin["access_token"], method="GET",
        )
        reset_item = next(
            item for item in reset_page["items"]
            if item["public_id"] == reset.application_id
        )
        # 管理页响应不得包含密码、新密码或密码摘要。
        if any("password" in key.lower() for key in reset_item):
            raise RuntimeError("密码重置审核响应泄露了密码字段")
        admin_request(
            f"/admin/password-resets/{reset.application_id}/decision",
            {"decision": "APPROVE"}, admin["access_token"],
        )
        new_password = secrets.token_urlsafe(20)
        client.complete_password_reset(new_password)
        old_rejected = False
        try:
            client.online_login(username, password)
        except Exception:
            old_rejected = True
        if not old_rejected:
            raise RuntimeError("完成密码重置后旧密码仍可登录")
        online = client.online_login(username, new_password)
        offline_after_reset = client.offline_login(username, new_password)
        if offline_after_reset.username != username:
            raise RuntimeError("密码重置后自动更新的许可证不能离线登录")
        account_page = admin_request(
            "/admin/users?page=1&page_size=100", None,
            admin["access_token"], method="GET",
        )
        listed_names = {item["username"] for item in account_page["items"]}
        admin_name = os.environ.get(
            "ACCEPTANCE_ADMIN_USERNAME", values["BOOTSTRAP_ADMIN_USERNAME"]
        )
        if admin_name in listed_names or username not in listed_names:
            raise RuntimeError("账号列表没有正确区分网页管理员和上位机注册账号")
        user_item = next(item for item in account_page["items"] if item["username"] == username)
        if user_item["online_status"] != "ONLINE":
            raise RuntimeError("在线登录后管理网页未显示ONLINE")
        if user_item["authorization_duration_days"] != 30:
            raise RuntimeError("服务器授权时长派生值不正确")
        client.logout(online)
        account_page = admin_request(
            "/admin/users?page=1&page_size=100", None,
            admin["access_token"], method="GET",
        )
        user_item = next(item for item in account_page["items"] if item["username"] == username)
        if user_item["online_status"] != "OFFLINE":
            raise RuntimeError("主动退出后管理网页未显示OFFLINE")
        admin_request(
            f"/admin/users/{user_item['public_id']}/revoke", {},
            admin["access_token"],
        )
        rejected = False
        try:
            client.online_login(username, password)
        except Exception:
            rejected = True
        if not rejected:
            raise RuntimeError("中止授权后账号仍可在线登录")
        print(f"服务器许可证全流程通过，验收账号：{username}")


if __name__ == "__main__":
    main()
