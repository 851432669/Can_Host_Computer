"""只记住最近成功登录的账号名，绝不保存密码。"""

from __future__ import annotations

import json
from pathlib import Path

from .paths import cloud_auth_data_dir


class RememberedAccountStore:
    """封装 RememberedAccountStore 相关状态与操作。"""
    def __init__(self, path: Path | None = None):
        """初始化 RememberedAccountStore，保存依赖并建立默认状态。"""
        self.path = path or cloud_auth_data_dir() / "remembered_account.json"

    def load(self) -> str:
        """查询并返回load相关数据或处理结果。"""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return str(data.get("username") or "")
        except (OSError, ValueError, TypeError):
            return ""

    def save(self, username: str) -> None:
        """创建或保存save相关数据或处理结果。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 文件结构仅包含账号名，禁止未来误把密码字段写入该文件。
        self.path.write_text(
            json.dumps({"username": username.strip()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
