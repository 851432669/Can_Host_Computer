"""回滚单向百分比、最终确认与定时器结束行为的 GUI 回归检查。"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel, QProgressBar, QWidget
from PyQt6.QtTest import QTest
from app.gui.upgrade_progress import UpgradeProgressView


class UpgradeProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """所有用例共用 Qt 应用，测试不访问 CAN 或账号存储。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """创建独立显示控件，以便测试计时而不修改主窗口或硬件。"""
        self.widget = QWidget()
        self.label = QLabel(self.widget)
        self.bar = QProgressBar(self.widget)
        self.view = UpgradeProgressView(self.label, self.bar)

    def tearDown(self):
        """停止计时并释放控件，防止跨用例遗留进度更新。"""
        self.view.stop()
        self.widget.close()

    def test_rollback_is_monotonic_and_only_confirmation_reaches_100(self):
        """时间变化不能让进度倒退，等待再久也不能自行判定完成。"""
        with patch("app.gui.upgrade_progress.time.monotonic", return_value=0) as clock:
            self.view.begin("rollback")
            self.assertNotIn("进度估算", self.label.text())
            values = [self.bar.value()]
            for seconds in (1, 3, 6, 12, 30, 2):
                clock.return_value = seconds
                self.view._advance_rollback()
                values.append(self.bar.value())
            self.assertEqual(self.bar.maximum(), 100)
            self.assertEqual(values, sorted(values))
            self.assertEqual(values[0], 0)
            self.assertEqual(values[-1], 99)
            self.assertNotIn("进度估算", self.label.text())
            self.view.succeed("rollback")
            self.assertEqual(self.bar.value(), 100)
            self.assertFalse(self.view._rollback_timer.isActive())
            self.view._advance_rollback()
            self.assertEqual(self.bar.value(), 100)

    def test_failure_freezes_percentage_and_timer_updates_are_delivered(self):
        """Qt 定时器确实推进进度，失败后冻结现值，延迟回调不能再次增加。"""
        with patch("app.gui.upgrade_progress.time.monotonic", return_value=0) as clock:
            self.view.begin("rollback")
            clock.return_value = 4
            QTest.qWait(250)
            self.assertEqual(self.bar.value(), 60)
            self.view.fail("rollback")
            clock.return_value = 60
            self.view._advance_rollback()
            self.assertEqual(self.bar.value(), 60)
            self.assertFalse(self.view._rollback_timer.isActive())
            self.assertIn("未确认成功", self.label.text())

    def test_new_flash_cancels_old_rollback_timer(self):
        """下一项烧录开始后，旧回滚计时不能覆盖分包进度。"""
        self.view.begin("rollback")
        self.view.begin("flash")
        self.view.update_transfer(1024, 4096)
        self.view._advance_rollback()
        self.assertEqual(self.bar.value(), 25)
        self.assertFalse(self.view._rollback_timer.isActive())


if __name__ == "__main__":
    unittest.main()
