"""从 MySql/.env 加载的服务器环境配置。"""

from __future__ import annotations

import os
import base64
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    """读取简单 KEY=VALUE 配置，无需额外依赖 python-dotenv。"""
    path = BASE_DIR / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "CAN Upgrade Authorization Server")
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://can_user:change_me@127.0.0.1:3306/can_upgrade?charset=utf8mb4",
    )
    jwt_secret: str = os.getenv("JWT_SECRET", "")
    jwt_access_minutes: int = int(os.getenv("JWT_ACCESS_MINUTES", "30"))
    refresh_days: int = int(os.getenv("REFRESH_DAYS", "14"))
    server_kek: str = os.getenv("SERVER_KEK", "")
    firmware_storage: Path = BASE_DIR / os.getenv("FIRMWARE_STORAGE", "storage/firmware")
    registration_organization: str = os.getenv(
        "REGISTRATION_ORGANIZATION", "Local Development"
    )
    auth_dev_return_codes: bool = os.getenv(
        "AUTH_DEV_RETURN_CODES", "true"
    ).lower() in ("1", "true", "yes", "on")

    def validate_secrets(self) -> None:
        if len(self.jwt_secret) < 32 or self.jwt_secret.startswith("replace_"):
            raise RuntimeError("JWT_SECRET must contain at least 32 characters")
        try:
            decoded = base64.urlsafe_b64decode(self.server_kek.encode("ascii"))
        except Exception as exc:
            raise RuntimeError("SERVER_KEK is not valid URL-safe base64") from exc
        if len(decoded) != 32:
            raise RuntimeError("SERVER_KEK must decode to exactly 32 bytes")


settings = Settings()
