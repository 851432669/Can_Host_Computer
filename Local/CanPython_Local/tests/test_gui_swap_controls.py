"""离屏验证主次分区界面、角色权限及 CAN 连接状态下的退出行为。"""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from app.gui.popovers import PopoverMessageBox as QMessageBox

from app.auth import AuthSession
from app.gui.main_window import MainWindow
from app.gui.workers import OperationWorker


class GuiSwapControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        """复用唯一 Qt 应用，测试不弹出真实窗口或连接 CAN 硬件。"""
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        """隔离审计库和界面记忆，保证不会修改用户已有数据。"""
        self.directory = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {"CAN_UPGRADE_DATA_DIR": self.directory.name})
        self.environment.start()
        self.logout_callback = Mock()
        self.window = MainWindow(AuthSession(
            "admin", "管理员", "TEST-PC", "ADMIN", "2099-01-01T00:00:00Z"
        ), self.logout_callback)
        self.window._poll_timer.stop()
        self.window._countdown_timer.stop()

    def tearDown(self) -> None:
        """先关闭窗口和 SQLite，再释放临时目录。"""
        self.window._operation_running = False  # 清理由本用例手动设置的模拟忙状态。
        self.window.close()
        self.environment.stop()
        self.directory.cleanup()

    def test_swap_label_and_chunk_packet_progress(self) -> None:
        """管理员显示回滚按钮，同时显示断点块、CAN 包号与进度条。"""
        self.assertEqual(self.window.rollback_button.text(), "回滚上一版本")
        self.window.update_progress(1024, 1100)
        self.assertIn("断点块：1/2", self.window.progress.text())
        self.assertIn("256/275包", self.window.progress.text())
        self.assertEqual(self.window.progress_bar.value(), 93)
        self.window.update_progress(1100, 1100)
        self.assertIn("断点块：2/2", self.window.progress.text())
        self.assertEqual(self.window.progress_bar.value(), 99)
        self.assertIn("正在校验", self.window.progress.text())

    def test_flash_100_percent_follows_success_log(self) -> None:
        """最终确认失败不能显示完成；成功日志必须先于进度条的 100%。"""
        self.window._operation_name = "flash"
        self.window.update_progress(1100, 1100)
        with patch.object(QMessageBox, "critical"), patch.object(self.window, "_run_pending_operation"):
            self.window.operation_failed("等待命令 0x12 应答超时")
        self.assertEqual(self.window.progress_bar.value(), 99)
        logged_at_completion = []
        with patch.object(self.window.progress_bar, "setValue", side_effect=
                          lambda percent: logged_at_completion.append(self.window.log.toPlainText())) as value:
            self.window.operation_finished({"message": "烧录完成，已跳转App"})
            value.assert_called_once_with(100)
            self.assertIn("烧录完成", logged_at_completion[0])

    def test_rollback_progress_finishes_or_stops_on_failure(self) -> None:
        """回滚从零开始，失败冻结百分比，收到成功结果后才显示 100%。"""
        self.window._operation_name = "rollback"
        self.window._upgrade_progress.begin("rollback")
        self.assertEqual(self.window.progress_bar.maximum(), 100)
        self.assertEqual(self.window.progress_bar.value(), 0)
        with patch.object(QMessageBox, "critical"), patch.object(self.window, "_run_pending_operation"):
            self.window.operation_failed("等待命令 0x17 应答超时")
        self.assertEqual(self.window.progress_bar.maximum(), 100)
        self.assertEqual(self.window.progress_bar.value(), 0)
        self.window._upgrade_progress.begin("rollback")
        self.window.operation_finished({
            "message": "回滚完成：上一版本已在Primary确认运行",
            "mode": "App", "slot": "Primary",
        })
        self.assertEqual(self.window.progress_bar.value(), 100)
        self.assertNotIn("Primary", self.window.log.toPlainText())
        self.assertNotIn("Primary", self.window.flash_page.mode_status.text())

    def test_app_mode_display_does_not_change_internal_status(self) -> None:
        """界面省略 Primary，协议及审计继续使用完整的设备状态。"""
        raw = "App 模式，当前运行 Primary App（可回退），版本 1_0_3"
        self.window._operation_name = "probe"
        self.window.operation_finished((raw, {}))
        self.assertEqual(self.window._current_mode, raw)
        self.assertNotIn("Primary", self.window.flash_page.mode_status.text())
        self.assertIn("版本 1_0_3", self.window.flash_page.mode_status.text())

    def test_worker_uses_internal_key_without_key_path(self) -> None:
        """固件页面没有密钥输入控件，工作线程只传固件与进度回调。"""
        self.assertFalse(hasattr(self.window.flash_page, "key"))
        with patch("app.gui.workers.CanBootHost") as factory:
            factory.return_value.detect_current_slot.return_value = "App 模式"
            factory.return_value.get_device_info.return_value = {
                "uid": "00112233445566778899AABB", "flash_kb": 128,
                "hardware_major": 1, "hardware_minor": 0,
                "protocol_version": 1, "app_version_code": 1_000_006,
            }
            worker = OperationWorker("flash", "pcan", "PCAN_USBBUS1", 125000, "app.hex",
                                     authorization_check=lambda op: None)
            worker.run()
            arguments = factory.return_value.flash.call_args.args
            self.assertEqual(arguments, ("app.hex",))
            self.assertTrue(callable(factory.return_value.flash.call_args.kwargs["progress"]))

    def test_manual_bin_path_is_rejected_before_worker_starts(self) -> None:
        """手动输入旧 BIN 路径时弹出格式提示，不能排队或创建烧录线程。"""
        self.window._connected = True
        self.window.firmware.setText("app.bin")
        with patch.object(QMessageBox, "warning") as warning, \
             patch.object(self.window, "_start") as start:
            self.window.start_operation("flash")
        self.assertIn("HEX", warning.call_args.args[2])
        start.assert_not_called()

    def test_rollback_confirmation_only_asks_for_confirmation(self) -> None:
        """回滚确认只描述用户决策；取消时不发送任何 CAN 操作。"""
        self.window._connected = True
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as question, \
             patch.object(self.window, "_start") as start:
            self.window.start_operation("rollback")
        self.assertEqual(question.call_args.args[2], "确定要回滚到上一版本吗？")
        start.assert_not_called()

    def test_idle_logout_disconnects_can(self) -> None:
        """没有烧录时，退出登录自动断开 CAN 并关闭当前连接会话。"""
        self.window._connected = True
        self.window.logout()
        self.assertFalse(self.window._connected)
        self.assertTrue(self.window._disconnect_requested)
        self.logout_callback.assert_called_once_with(self.window)

    def test_failure_preserves_audit_detail_but_displays_user_advice(self) -> None:
        """验证界面转换发生在原始故障入库之后，开发码不会出现在弹窗和界面日志。"""
        raw = '命令 0x12 失败：HMAC-SHA256 认证失败，状态码=0x08，序号=123'
        self.window._operation_name = 'flash'
        with patch.object(self.window, '_finish_audit_upgrade') as audit, \
             patch.object(self.window, '_run_pending_operation'), \
             patch.object(QMessageBox, 'critical') as dialog:
            self.window.operation_failed(raw)
        audit.assert_called_once_with(False, raw)
        self.assertIn('密钥', dialog.call_args.args[2])
        self.assertNotIn('0x12', dialog.call_args.args[2])
        self.assertNotIn('0x12', self.window.log.toPlainText())

    def test_logout_waits_for_probe_thread_release(self) -> None:
        """正在状态轮询时不直接关闭窗口，等后台线程释放硬件句柄。"""
        self.window._connected = True
        self.window._operation_running = True
        self.window._operation_name = "probe"
        self.window.logout()
        self.assertTrue(self.window._logout_pending)
        self.logout_callback.assert_not_called()
        self.window._operation_running = False
        self.window._operation_thread_finished()
        self.assertFalse(self.window._connected)
        self.logout_callback.assert_called_once_with(self.window)

    def test_flash_in_progress_cannot_logout(self) -> None:
        """从数据发送到最终确认都属于烧录任务，期间不允许退出登录。"""
        self.window._operation_running = True
        self.window._operation_name = "flash"
        with patch.object(QMessageBox, "warning") as warning:
            self.window.logout()
        warning.assert_called_once()
        self.assertFalse(self.window._logout_pending)
        self.logout_callback.assert_not_called()

    def test_worker_returns_primary_rollback_result(self) -> None:
        """回滚返回的是状态说明，不应当再拼接成旧 A/B 槽位名称。"""
        with patch("app.gui.workers.CanBootHost") as factory:
            factory.return_value.rollback_app.return_value = "上一版本已在Primary确认运行"
            worker = OperationWorker("rollback", "pcan", "PCAN_USBBUS1", 125000,
                                     authorization_check=lambda op: None)
            results = []
            worker.finished.connect(results.append)
            worker.run()
            self.assertEqual(results[0]["slot"], "Primary")
            self.assertEqual(results[0]["message"], "回滚完成：上一版本已在Primary确认运行")
            factory.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
