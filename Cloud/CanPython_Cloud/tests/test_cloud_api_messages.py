"""云端账号API面向普通用户的错误文案测试。"""

import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from app.cloud_auth.api_client import CloudAccountApi, CloudServerError


class _ErrorBody:
    def read(self) -> bytes:
        return b'{"detail":[{"loc":["body","username"],"msg":"required"}]}'

    def close(self) -> None:
        pass


class CloudApiMessageTests(unittest.TestCase):
    def test_login_validation_details_are_hidden(self) -> None:
        error = HTTPError("http://server", 422, "invalid", {}, _ErrorBody())
        try:
            with patch("app.cloud_auth.api_client.urlopen", side_effect=error):
                with self.assertRaisesRegex(CloudServerError, "请检查账号和密码是否输入正确"):
                    CloudAccountApi("http://server").login("", "", "machine-id")
        finally:
            error.close()


if __name__ == "__main__":
    unittest.main()
