"""Cloud 上位机访问云服务器时使用的集中配置。

默认指向正式公网域名；开发和测试环境可通过环境变量临时覆盖，
避免在认证服务、烧录补传等模块中重复写死服务器地址。
"""

from __future__ import annotations

import os


DEFAULT_CLOUD_SERVER_URL = "https://cantestwisdom.abrdns.com"
SERVER_URL_ENV_NAME = "CAN_CLOUD_SERVER_URL"


def cloud_server_url() -> str:
    """返回规范化后的服务器根地址，不包含末尾斜杠。"""
    configured = os.getenv(SERVER_URL_ENV_NAME, "").strip()
    return (configured or DEFAULT_CLOUD_SERVER_URL).rstrip("/")
