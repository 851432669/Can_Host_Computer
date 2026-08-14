"""只记住最近成功登录的账号名，绝不保存密码。"""

from __future__ import annotations

import json
from pathlib import Path

from .paths import cloud_auth_data_dir


class RememberedAccountStore:
    def __init__(self, path: Path | None = None):
        self.path = path or cloud_auth_data_dir() / "remembered_account.json"

    def load(self) -> str:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return str(data.get("username") or "")
        except (OSError, ValueError, TypeError):
            return ""

    def save(self, username: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 文件结构仅包含账号名，禁止未来误把密码字段写入该文件。
        self.path.write_text(
            json.dumps({"username": username.strip()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
