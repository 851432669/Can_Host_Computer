"""Cloud 上位机正式环境与本地测试环境选择测试。"""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from app.cloud_auth.server_config import (
    DEFAULT_CLOUD_SERVER_URL,
    LOCAL_CLOUD_SERVER_URL,
    local_test_data_root,
    resolve_cloud_server_url,
    server_environment_text,
)


class CloudServerConfigTests(unittest.TestCase):
    """验证服务器选择优先级，避免测试环境误连正式数据库。"""

    def test_default_uses_public_cloud_server(self) -> None:
        """未提供覆盖配置时必须连接正式公网服务器。"""
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_cloud_server_url(), DEFAULT_CLOUD_SERVER_URL)

    def test_local_switch_uses_loopback_server(self) -> None:
        """本地测试开关固定使用 Docker 映射的 8080 端口。"""
        self.assertEqual(
            resolve_cloud_server_url(local_test=True), LOCAL_CLOUD_SERVER_URL
        )
        self.assertEqual(
            server_environment_text(LOCAL_CLOUD_SERVER_URL), "本地测试服务器"
        )

    def test_explicit_url_has_highest_priority(self) -> None:
        """显式测试地址优先于环境变量并自动移除末尾斜杠。"""
        with patch.dict(os.environ, {"CAN_CLOUD_SERVER_URL": "https://env.example"}):
            self.assertEqual(
                resolve_cloud_server_url("http://192.168.1.20:8080/", local_test=False),
                "http://192.168.1.20:8080",
            )

    def test_local_test_data_is_isolated_from_production(self) -> None:
        """本地测试数据统一放入 local_test 子目录。"""
        with patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Temp\LocalAppData"}):
            self.assertEqual(
                local_test_data_root(),
                Path(r"C:\Temp\LocalAppData") / "STM32CANUpgrade" / "local_test",
            )


if __name__ == "__main__":
    unittest.main()
