"""设备连接按钮颜色回归：只绘制离屏控件，不连接真实设备。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest.mock import Mock
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication, QPushButton, QStyle, QStyleOptionButton
from app.gui.pages.connection_page import ConnectionPage
from app.gui.theme import WORKSPACE_STYLE


class ConnectionAccentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """为两版使用相同的离屏 Qt 绘制环境，不加载登录服务。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """注入空历史和假连接回调，保持界面测试与硬件/存储隔离。"""
        self.connect = Mock()
        self.page = ConnectionPage(self.connect, lambda *args: {"items": [], "total": 0})
        self.page.setStyleSheet(WORKSPACE_STYLE)
        self.button = self.page.connect_button
        self.button.ensurePolished()

    def tearDown(self):
        """释放本项创建的控件，不留下窗口或设备句柄。"""
        self.page.close()
        self.page.deleteLater()
        self.app.processEvents()

    def color(self, button, state):
        """使用 Qt 实际绘制指定状态，从无文字区域读取填充色而非只匹配 CSS 文本。"""
        button.ensurePolished()
        option = QStyleOptionButton()
        option.initFrom(button)
        option.state = state
        image = QImage(button.size(), QImage.Format.Format_RGB32)
        image.fill(0)
        painter = QPainter(image)
        button.style().drawControl(QStyle.ControlElement.CE_PushButton,
                                   option, painter, button)
        painter.end()
        return image.pixelColor(12, 12).name()

    def test_bright_blue_and_interaction_states(self):
        """连接入口恢复旧版 #2f80ed；悬停/按下加深，禁用时使用浅色。"""
        enabled = QStyle.StateFlag.State_Enabled
        for state, expected in (
            (enabled, "#2f80ed"),
            (enabled | QStyle.StateFlag.State_MouseOver, "#2672d8"),
            (enabled | QStyle.StateFlag.State_Sunken, "#2064bf"),
            (QStyle.StateFlag.State_None, "#cfdef2"),
        ):
            with self.subTest(state=state):
                self.assertEqual(self.color(self.button, state), expected)

    def test_connection_callback_and_other_primary_button_unchanged(self):
        """只改设备连接入口；点击回调、原主按钮配色、连接区高度保持不变。"""
        self.button.click()
        self.connect.assert_called_once_with(False)
        self.assertEqual(self.button.objectName(), "connectDeviceButton")
        self.assertGreaterEqual(self.button.minimumHeight(), 72)
        primary = QPushButton("确认", self.page)
        primary.setObjectName("primaryButton")
        self.assertEqual(self.color(primary, QStyle.StateFlag.State_Enabled), "#41658a")


if __name__ == "__main__":
    unittest.main()
