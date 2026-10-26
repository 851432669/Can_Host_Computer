"""自检执行真实合成密码学向量，故障用例只替换输出，不连接设备。"""
import unittest
from unittest.mock import patch
from app.security import component_selfcheck as check


class ComponentSelfcheckTests(unittest.TestCase):
    def test_actual_crypto_backend_and_golden_vector(self):
        """真实执行加密/认证/解密，源码与原生路径使用同一向量。"""
        check.check_component_operations()

    def test_bad_cipher_or_decrypt_result_cannot_emit_success(self):
        """仅成功导入不够；后端失败或错误结果必须停止自检。"""
        with patch.object(check, "prepare_firmware_image", return_value=(b"", b"", b"", 0)):
            with self.assertRaisesRegex(RuntimeError, "自检失败"):
                check.check_component_operations()
        with patch.object(check, "open_firmware_image", return_value=b"incorrect"):
            with self.assertRaisesRegex(RuntimeError, "自检失败"):
                check.check_component_operations()
