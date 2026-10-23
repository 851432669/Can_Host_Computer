"""授权失效与 CAN 收尾协调回归；仅使用假窗口、假线程和假按钮。"""
import unittest
from unittest.mock import Mock
from app.gui.authorization_exit import AuthorizationExitController


class FakeWindow(AuthorizationExitController):
    def __init__(self):
        """只提供协调器依赖，不创建 GUI、数据库、网络或真实设备。"""
        self._operation_running = True
        self._active_can_thread = Mock()
        self._active_can_thread.isRunning.return_value = True
        self._pending_operation = "rollback"
        self._requested_operations = {"rollback"}
        self._poll_timer = Mock()
        self.log = Mock()
        self.connect_button = Mock()
        self.flash_button, self.jump_button, self.reset_button, self.rollback_button = [Mock() for _ in range(4)]


class AuthorizationExitTests(unittest.TestCase):
    def test_revocation_blocks_new_work_and_waits_for_can_thread(self):
        """收到撤销通知时不提前退出、不终止线程；清空队列，收尾后仅回调一次。"""
        window, callback = FakeWindow(), Mock()
        window.defer_authorization_exit("已撤销", callback)
        self.assertTrue(window.authorization_exit_pending())
        self.assertIsNone(window._pending_operation)
        self.assertEqual(window._requested_operations, set())
        callback.assert_not_called()
        window._active_can_thread.terminate.assert_not_called()
        window._poll_timer.stop.assert_called_once()
        window._operation_running = False
        self.assertTrue(window.can_task_running())  # 结果已返回，但 QThread 尚未结束。
        window._active_can_thread = None
        self.assertTrue(window.finish_authorization_exit())
        callback.assert_called_once_with(window, "已撤销")
        self.assertFalse(window.finish_authorization_exit())

    def test_idle_revocation_exits_without_delay(self):
        """没有在途任务时立即执行上层退出回调，无需等待固定倒计时。"""
        window, callback = FakeWindow(), Mock()
        window._operation_running = False
        window._active_can_thread = None
        window.defer_authorization_exit("已撤销", callback)
        callback.assert_called_once_with(window, "已撤销")


if __name__ == "__main__":
    unittest.main()
