"""云端账号API面向普通用户的错误文案测试。"""

import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from app.cloud_auth.api_client import CloudAccountApi, CloudServerError


class _ErrorBody:
    def read(self) -> bytes:
        return b'{"detail":[{"loc":["body","username"],"msg":"required"}]}'

    def close(self) -> None:
        pass


class _AuthorizationExpiredBody(_ErrorBody):
    def read(self) -> bytes:
        return b'{"code":"AUTHORIZATION_EXPIRED","message":"authorization expired"}'


class CloudApiMessageTests(unittest.TestCase):
    def test_login_validation_details_are_hidden(self) -> None:
        error = HTTPError("http://server", 422, "invalid", {}, _ErrorBody())
        try:
            with patch("app.cloud_auth.api_client.urlopen", side_effect=error):
                with self.assertRaisesRegex(CloudServerError, "请检查账号和密码是否输入正确"):
                    CloudAccountApi("http://server").login("", "", "machine-id")
        finally:
            error.close()

    def test_network_failure_is_reported_as_server_offline(self) -> None:
        """公网正常但API不可用时，应明确提示服务器下线。"""
        with patch("app.cloud_auth.api_client.internet_is_available", return_value=True):
            with patch(
                "app.cloud_auth.api_client.urlopen",
                side_effect=URLError("connection refused"),
            ):
                with self.assertRaisesRegex(CloudServerError, "^服务器下线$"):
                    CloudAccountApi("http://server").register({"username": "tester"})

    def test_local_network_failure_asks_user_to_check_network(self) -> None:
        """公网也不可用时，不能把用户网络问题误报为服务器下线。"""
        with patch("app.cloud_auth.api_client.internet_is_available", return_value=False):
            with patch(
                "app.cloud_auth.api_client.urlopen",
                side_effect=URLError("network unreachable"),
            ):
                with self.assertRaisesRegex(CloudServerError, "^请检查网络$"):
                    CloudAccountApi("http://server").apply_password_reset(
                        "tester", "machine-id"
                    )

    def test_gateway_failure_is_reported_as_server_offline(self) -> None:
        error = HTTPError("http://server", 503, "unavailable", {}, _ErrorBody())
        try:
            with patch("app.cloud_auth.api_client.urlopen", side_effect=error):
                with self.assertRaisesRegex(CloudServerError, "^服务器下线$"):
                    CloudAccountApi("http://server").apply_password_reset(
                        "tester", "machine-id"
                    )
        finally:
            error.close()

    def test_online_login_reports_authorization_expired(self) -> None:
        error = HTTPError("http://server", 403, "forbidden", {}, _AuthorizationExpiredBody())
        try:
            with patch("app.cloud_auth.api_client.urlopen", side_effect=error):
                with self.assertRaisesRegex(CloudServerError, "^账号授权到期$"):
                    CloudAccountApi("http://server").login(
                        "tester", "secret", "machine-id"
                    )
        finally:
            error.close()


if __name__ == "__main__":
    unittest.main()
