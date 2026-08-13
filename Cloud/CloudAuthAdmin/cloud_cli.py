"""在线签发命令行入口，后续 PyQt 界面可直接复用 cloud_client。"""

from __future__ import annotations

import argparse
from getpass import getpass
from pathlib import Path

from cloud_client.api import CloudApiClient, CloudApiError
from cloud_client.signer import LocalEd25519Signer
from cloud_client.workflow import OnlineSigningWorkflow


ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="CAN Cloud 在线授权签发")
    parser.add_argument("--server", default="http://127.0.0.1:8080")
    parser.add_argument("--key", type=Path, default=ROOT / "keys" / "admin_private_key.pem")
    args = parser.parse_args()

    username = input("管理员账号：").strip()
    password = getpass("管理员密码：")
    api = CloudApiClient(args.server)
    try:
        user = api.login(username, password)
        signer = LocalEd25519Signer(args.key)
        workflow = OnlineSigningWorkflow(api, signer)
        key = workflow.ensure_public_key_registered("CloudAuthAdmin 主签发密钥")
        print(f"已登录：{user['display_name']}，签名密钥：{key['key_id']}")
        pending = workflow.pending()
        if not pending:
            print("当前没有等待签名的授权申请。")
            return 0
        for item in pending:
            answer = input(
                f"签发 {item['request_type']} 申请 {item['public_id']}，"
                f"有效期至 {item['requested_expires_at']}？[y/N] "
            ).strip().lower()
            if answer != "y":
                continue
            result = workflow.sign_request(item["public_id"])
            print(
                f"签发完成：账号 {result['username']}，到期时间 {result['expires_at']}"
            )
        return 0
    except (CloudApiError, OSError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
