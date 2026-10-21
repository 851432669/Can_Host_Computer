"""验证故障提示可操作、不暴露命令码，也不把丢失应答当成确定的设备故障。"""
import unittest

from app.presentation.can_failures import can_failure_message


class CanFailureMessageTests(unittest.TestCase):
    def test_fault_injection_timeouts_have_actionable_messages(self):
        """覆盖用户故障测试中出现的模式切换、升级准备与回滚超时。"""
        for operation, raw, expected in (
            ('reset', '等待 App 写入升级标志应答超时', '切换结果尚未确认'),
            ('jump', '等待命令 0x01 应答超时', '是否已启动'),
            ('flash', '等待命令 0x02 应答超时', '无法开始烧录'),
            ('rollback', '等待命令 0x17 应答超时；最后状态：未识别', '回滚结果尚未确认'),
        ):
            with self.subTest(operation=operation):
                text = can_failure_message(operation, raw)
                self.assertIn(expected, text)
                self.assertIn('处理建议：', text)
                self.assertNotIn('0x', text)
                self.assertNotIn('状态码', text)

    def test_missing_rollback_image_is_distinct_from_timeout(self):
        text = can_failure_message('rollback', '命令 0x17 失败，状态码=0x07，值=0x08008189')
        self.assertIn('没有通过校验的上一版本', text)
        self.assertNotIn('0x', text)

    def test_authentication_failure_recommends_matching_key(self):
        text = can_failure_message('flash', '命令 0x12 失败：HMAC-SHA256 认证失败，状态码=0x08')
        self.assertIn('固件安全认证未通过', text)
        self.assertIn('密钥', text)

    def test_finish_timeout_does_not_claim_success_or_definite_failure(self):
        text = can_failure_message('flash', '等待命令 0x12 应答超时')
        self.assertIn('结果尚未确认', text)
        self.assertIn('不要反复点击回滚', text)

    def test_unknown_error_keeps_technical_data_out_of_ui(self):
        text = can_failure_message('flash', '未知内部故障 0xAB data=1234')
        self.assertNotIn('0xAB', text)
        self.assertIn('诊断日志', text)

    def test_bus_error_does_not_assert_power_loss(self):
        text = can_failure_message('flash', 'CAN 接收失败：Bus error heavy warning limit')
        self.assertIn('CAN 总线错误较多', text)
        self.assertIn('波特率', text)
        self.assertNotIn('已经掉电', text)
