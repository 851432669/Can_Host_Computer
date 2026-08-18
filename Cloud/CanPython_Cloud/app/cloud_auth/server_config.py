"""Cloud 上位机访问云服务器时使用的集中配置。

默认指向正式公网域名；开发和测试环境可通过环境变量临时覆盖，
避免在认证服务、烧录补传等模块中重复写死服务器地址。
"""

from __future__ import annotations

import os
from pathlib import Path


DEFAULT_CLOUD_SERVER_URL = "https://cantestwisdom.abrdns.com"
LOCAL_CLOUD_SERVER_URL = "http://127.0.0.1:8080"
SERVER_URL_ENV_NAME = "CAN_CLOUD_SERVER_URL"


def cloud_server_url() -> str:
    """返回规范化后的服务器根地址，不包含末尾斜杠。"""
    configured = os.getenv(SERVER_URL_ENV_NAME, "").strip()
    return (configured or DEFAULT_CLOUD_SERVER_URL).rstrip("/")


def resolve_cloud_server_url(
    explicit_url: str | None = None, *, local_test: bool = False,
) -> str:
    """按照命令行、本地测试、环境变量、正式地址的顺序选择服务器。"""
    if explicit_url and explicit_url.strip():
        return explicit_url.strip().rstrip("/")
    if local_test:
        return LOCAL_CLOUD_SERVER_URL
    return cloud_server_url()


def server_environment_text(server_url: str) -> str:
    """返回适合登录界面显示的服务器环境名称。"""
    normalized = server_url.rstrip("/").casefold()
    if normalized in {
        LOCAL_CLOUD_SERVER_URL.casefold(),
        "http://localhost:8080",
    }:
        return "本地测试服务器"
    return "正式云端服务器"


def local_test_data_root() -> Path:
    """返回本地服务器测试专用目录，避免污染正式许可证和审计数据。"""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "STM32CANUpgrade" / "local_test"
