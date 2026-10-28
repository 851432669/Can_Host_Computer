"""设备选择及共享状态卡回归；离屏运行，不连接真实CAN或服务器。"""
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from app.gui.popovers import PopoverMessageBox as QMessageBox
from app.devices.targets import AUTO_TARGET, C542_TARGET, F103_TARGET, assess_device
from app.gui.main_window import MainWindow
from app.gui.widgets.device_status_card import DeviceStatusCard

INFO = {
    "uid": "49FF6F065065715057401467", "flash_kb": 128, "protocol_version": 1,
    "hardware_major": 1, "hardware_minor": 0, "app_version_code": 1_002_003,
}
MODE = "App 模式，当前运行 Primary App（可回退），版本 1_2_3"


class DeviceUiTests(unittest.TestCase):
    """两个分发版本运行相同用例；断言界面与控制入口，不猜测芯片型号。"""

    @classmethod
    def setUpClass(cls):
        """测试只保留一个Qt应用，不触发登录或网络。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """每次使用临时设置和审计库，不覆盖真实账号、记忆及历史记录。"""
        self.directory = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {"CAN_UPGRADE_DATA_DIR": self.directory.name})
        self.environment.start()
        self.window = MainWindow()
        self.window._poll_timer.stop()
        self.window._countdown_timer.stop()

    def tearDown(self):
        """清理控件和SQLite，避免回归测试保留句柄。"""
        self.window._operation_running = False  # 清理由本用例手动设置的模拟忙状态。
        self.window.close()
        self.environment.stop()
        self.directory.cleanup()

    def _feed(self, mode=MODE, info=None):
        """模拟现有工作线程返回结果，验证仍走原始轮询完成入口。"""
        self.window._operation_name = "probe"
        self.window.operation_finished((mode, dict(INFO if info is None else info)))
        self.window._poll_timer.stop()

    def test_wide_layout_and_disabled_future_target(self):
        """宽屏默认尺寸和两行连接区；C542未适配项不能被用户选择。"""
        self.assertEqual((self.window.width(), self.window.height()), (1280, 800))
        target = self.window.target_device
        self.assertEqual(target.currentData(), AUTO_TARGET)
        self.assertFalse(target.model().item(target.findData(C542_TARGET)).isEnabled())
        self.assertIsInstance(self.window.connection_page.device_card, DeviceStatusCard)
        self.assertIsInstance(self.window.flash_page.device_card, DeviceStatusCard)
        grid = self.window.connect_button.parentWidget().layout()
        self.assertEqual(grid.getItemPosition(grid.indexOf(self.window.connect_button)), (0, 4, 2, 1))

    def test_card_only_shows_target_mode_version_uid_and_partition(self):
        """精简界面不展示产品ID、型号未上报、硬件版本及协议文字，内部兼容校验仍保留。"""
        self._feed()
        for page in (self.window.connection_page, self.window.flash_page):
            card = page.device_card
            self.assertEqual(card.model_value.text(), "STM32F103CBT6")
            self.assertFalse(hasattr(card, "product_value"))
            self.assertEqual(card.uid_value.text(), INFO["uid"])
            self.assertEqual(card.version_value.text(), "1_2_3")
            self.assertNotIn("Primary", card.mode_value.text())
            self.assertIn("版本 1_2_3", page.mode_status.text())
            self.assertEqual(card.details_value.text(),
                             "上位机配置：STM32F103CBT6 Primary/Secondary Swap，HEX运行基址0x08008000，App上限44KB")
            self.assertNotIn("硬件版本", card.details_value.text())
            self.assertNotIn("设备信息协议", card.details_value.text())
        self.assertTrue(self.window.flash_page.compatibility_status.isHidden())
        self.assertFalse(self.window.target_device.isEnabled())

    def test_details_copy_and_boot_countdown(self):
        """UID可复制，详情可展开；倒计时只在Boot显示，不挤占App区域。"""
        self._feed("Boot 模式")
        card = self.window.connection_page.device_card
        card.copy_button.click()
        self.assertEqual(self.app.clipboard().text(), INFO["uid"])
        card.details_button.click()
        self.assertFalse(card.details_value.isHidden())
        self.window.auto_recovery_status.setText("自动恢复：34s")
        self.assertEqual(card.recovery_value.text(), "自动恢复：34s")
        self.assertFalse(card.recovery_value.isHidden())
        self._feed()
        self.assertTrue(card.recovery_value.isHidden())

    def test_target_memory_lock_and_disconnect_clear(self):
        """记忆目标配置；CAN连接后锁定，断开后清除UID并恢复选择。"""
        target = self.window.target_device
        target.setCurrentIndex(target.findData(F103_TARGET))
        self.assertEqual(self.window._settings.value("can/target"), F103_TARGET)
        self._feed()
        self.assertFalse(target.isEnabled())
        self.window._disconnect_can_state("测试断开")
        self.assertTrue(target.isEnabled())
        self.assertEqual(self.window.flash_page.device_card.uid_value.text(), "--")
        self.assertEqual(self.window.flash_page.device_card.version_value.text(), "--")
        self.assertFalse(self.window.flash_page.device_card.details_button.isEnabled())
        target.setCurrentIndex(target.findData(AUTO_TARGET))
        self.window._settings.setValue("can/target", F103_TARGET)
        self.window._restore_device_target()
        self.assertEqual(target.currentData(), F103_TARGET)
        self.window._settings.setValue("can/target", C542_TARGET)
        self.window._restore_device_target()
        self.assertEqual(target.currentData(), AUTO_TARGET)

    def test_incompatible_device_cannot_start_or_queue_flash(self):
        """明确型号不符时禁止命令，下一次读到兼容设备后恢复按钮。"""
        self._feed(info={**INFO, "mcu_model": "STM32C542RCT6", "flash_kb": 256})
        self.assertFalse(self.window.flash_button.isEnabled())
        self.assertFalse(self.window.flash_page.compatibility_status.isHidden())
        with patch.object(QMessageBox, "warning") as warning, patch.object(self.window, "_start") as start:
            self.window.start_operation("reset")
            warning.assert_called_once()
            start.assert_not_called()
            self.window._pending_operation = "reset"
            self.window._requested_operations.add("reset")
            self.window._run_pending_operation()
            start.assert_not_called()
        self.assertNotIn("reset", self.window._requested_operations)
        self._feed()
        self.assertTrue(self.window.flash_button.isEnabled())
        self.assertTrue(self.window.flash_page.compatibility_status.isHidden())

    def test_probe_failure_clears_previous_uid(self):
        """读失败不能把上一台设备的数据继续当作当前设备信息。"""
        self._feed()
        self.window.operation_failed("等待命令0x04应答超时")
        self.assertEqual(self.window.connection_page.device_card.uid_value.text(), "--")
        self.assertEqual(self.window.flash_page.device_card.version_value.text(), "--")

    def test_explicit_information_and_simulator(self):
        """未来明确的型号字段可展示，但不改变当前协议；模拟状态必须有标识。"""
        self._feed(info={**INFO, "mcu_model": "STM32F103CBT6", "product_id": "TBOX-1"})
        card = self.window.connection_page.device_card
        self.assertEqual(card.model_value.text(), "STM32F103CBT6")
        self.assertFalse(hasattr(card, "product_value"))
        self.window.interface.setCurrentText("Virtual CAN")
        self._feed()
        self.assertIn("模拟", card.model_value.text())
        self.assertFalse(hasattr(card, "product_value"))

    def test_policy_rejects_capacity_and_protocol_mismatch(self):
        """能力不符不能套用F103配置；无新字段的旧设备保持既有兼容行为。"""
        self.assertTrue(assess_device({**INFO, "flash_kb": 255}).reason)
        self.assertTrue(assess_device({**INFO, "protocol_version": 9}).reason)
        self.assertFalse(assess_device({}).reason)
        self.assertFalse(assess_device(INFO, F103_TARGET).reason)
        self.assertTrue(assess_device(INFO, C542_TARGET).reason)

    def test_layout_keeps_mode_visible_and_history_usable(self):
        """最小窗口仍须展示模式和日志，不能因Ignored尺寸策略把模式压成零宽。"""
        self._feed()
        self.window.resize(1040, 700)
        self.window.show()
        self.app.processEvents()
        card = self.window.connection_page.device_card
        self.assertGreater(card.mode_value.width(), 80)
        self.assertGreater(self.window.connection_page.history.height(), 150)
        self.assertEqual(self.window.width(), 1040)
        self.window.close()
        self.assertFalse(self.window._poll_timer.isActive())
        self.assertFalse(self.window._countdown_timer.isActive())


if __name__ == "__main__":
    unittest.main()

