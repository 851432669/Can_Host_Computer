"""集中读取环境变量，业务模块不得自行访问 ``os.environ``。"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path


def _load_env_file() -> None:
    """本地开发可读取项目根目录 .env，Docker 中仍以环境变量为准。"""
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    """服务配置。

    Docker 通过环境变量注入生产配置；本地直接运行时可读取项目根目录的
    ``.env``。敏感值不设置可用默认值，避免误把开发密钥带到服务器。
    """

    app_name: str
    app_env: str
    api_prefix: str
    database_url: str
    jwt_secret: str
    jwt_access_minutes: int
    refresh_token_days: int
    bootstrap_admin_username: str
    bootstrap_admin_password: str
    bootstrap_admin_display_name: str
    cors_origins: str
    license_signing_private_key: str

    @property
    def cors_origin_list(self) -> list[str]:
        """解析配置中的跨域来源白名单。"""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    """每个进程只构造一次不可变含义的配置对象。"""
    _load_env_file()
    required = ("DATABASE_URL", "JWT_SECRET", "BOOTSTRAP_ADMIN_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"缺少必要环境变量：{', '.join(missing)}")
    jwt_secret = os.environ["JWT_SECRET"]
    if len(jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET 至少需要32个字符")
    return Settings(
        app_name=os.getenv("APP_NAME", "CAN升级云端服务"),
        app_env=os.getenv("APP_ENV", "development"),
        api_prefix=os.getenv("API_PREFIX", "/api/v1"),
        database_url=os.environ["DATABASE_URL"],
        jwt_secret=jwt_secret,
        jwt_access_minutes=int(os.getenv("JWT_ACCESS_MINUTES", "30")),
        refresh_token_days=int(os.getenv("REFRESH_TOKEN_DAYS", "14")),
        bootstrap_admin_username=os.getenv("BOOTSTRAP_ADMIN_USERNAME", "admin"),
        bootstrap_admin_password=os.environ["BOOTSTRAP_ADMIN_PASSWORD"],
        bootstrap_admin_display_name=os.getenv(
            "BOOTSTRAP_ADMIN_DISPLAY_NAME", "系统管理员"
        ),
        cors_origins=os.getenv(
            "CORS_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080"
        ),
        license_signing_private_key=os.getenv(
            "LICENSE_SIGNING_PRIVATE_KEY", "/run/secrets/license_private_key.pem"
        ),
    )
