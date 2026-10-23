"""任务最终入口授权回归：拒绝时不得打开物理或虚拟 CAN，也不得访问固件密钥。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest.mock import Mock, patch
from app.gui.workers import OperationWorker
from app.security.operation_policy import bind_operation_check, check_role


class WorkerAuthorizationTests(unittest.TestCase):
    def run_worker(self, operation, backend="pcan", check=None):
        """同步运行假任务，捕获错误信号；不会创建 Qt 工作线程或真实适配器。"""
        worker = OperationWorker(operation, backend, "TEST", 125000,
                                 authorization_check=check)
        errors = []
        worker.failed.connect(errors.append)
        worker.run()
        return errors

    def test_missing_or_failed_authorization_never_opens_can(self):
        """任何写操作，包括 Virtual CAN 与 EEPROM 写测试，都不能跳过认证。"""
        with patch("app.gui.workers.CanBootHost") as factory:
            for backend in ("pcan", "virtual"):
                for operation in ("flash", "rollback", "reset", "jump", "diagnostics_test"):
                    with self.subTest(operation=operation, backend=backend):
                        self.assertIn("登录授权", self.run_worker(operation, backend)[0])
            denied = Mock(side_effect=ValueError("授权已到期"))
            self.assertIn("已到期", self.run_worker("flash", check=denied)[0])
            factory.assert_not_called()

    def test_unknown_operation_is_not_treated_as_reset(self):
        """未知字符串不能落入原 else 分支，形成不经授权的复位旁路。"""
        with patch("app.gui.workers.CanBootHost") as factory:
            self.assertIn("不支持", self.run_worker("unknown")[0])
            factory.assert_not_called()

    def test_authorization_finishes_before_can_and_runs_once(self):
        """授权通过才打开句柄；不在烧录中途因授权变化打断写入。"""
        order = []
        check = Mock(side_effect=lambda op: order.append("authorized"))
        with patch("app.gui.workers.CanBootHost") as factory:
            host = factory.return_value
            factory.side_effect = lambda *args: (order.append("open"), host)[1]
            host.rollback_app.return_value = "done"
            self.assertEqual(self.run_worker("rollback", check=check), [])
        self.assertEqual(order, ["authorized", "open"])
        check.assert_called_once_with("rollback")

    def test_context_identity_cannot_change_after_queueing(self):
        """绑定任务后更换账号身份必须拒绝，不能把排队请求借给另一个账号。"""
        session = Mock(username="qa", machine_id="TEST")
        service = Mock()
        check = bind_operation_check(service, session)
        session.username = "other"
        with self.assertRaisesRegex(ValueError, "会话无效"):
            check("flash")
        service.authorize_operation.assert_not_called()

    def test_role_policy_is_fail_closed(self):
        """未知角色/操作默认拒绝，USER 不能回滚，ADMIN 可回滚。"""
        check_role("ADMIN", "rollback")
        check_role("USER", "flash")
        for role, operation in (("USER", "rollback"), ("UNKNOWN", "flash"), ("ADMIN", "unknown")):
            with self.subTest(role=role, operation=operation), self.assertRaises(ValueError):
                check_role(role, operation)


if __name__ == "__main__":
    unittest.main()
