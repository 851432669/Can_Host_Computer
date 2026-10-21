"""紧凑登录与高清标识回归；不使用真实账号、密码或服务器数据。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PyQt6.QtCore import QEvent, QPoint, QRect
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QWidget

from app.auth.service import LocalAuthorizationService
from app.auth.store import LocalAuthStore
from app.gui.login_window import LoginWindow


def create_window(folder):
    """测试与预览复用同一窗口创建入口；只打开临时本地授权库。"""
    service = LocalAuthorizationService(LocalAuthStore(folder / "auth.db"))
    return service, LoginWindow(service, lambda session: None, Path("missing.ico"))

class CompactLoginTests(unittest.TestCase):
    """所有记录写入临时目录；页面切换与渲染不能触发服务器请求或账号操作。"""

    @classmethod
    def setUpClass(cls):
        """用离屏 Qt 应用验收布局，不操作桌面窗口。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """每项测试使用独立的授权/许可证目录，原账号、记忆密码和图标原图不变。"""
        self.directory = tempfile.TemporaryDirectory()
        self.service, self.window = create_window(Path(self.directory.name))
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        """先关闭窗口再释放服务与目录，避免遗留动画计时器和数据库句柄。"""
        self.window.close()
        self.service.close()
        self.app.processEvents()
        self.directory.cleanup()

    def test_size_and_removed_brand(self):
        """窗口采用 QQ 截图近似尺寸；中央不再显示产品标题文字。"""
        self.assertEqual((self.window.width(), self.window.height()), (320, 460))
        texts = [item.text() for item in self.window.findChildren(QLabel)]
        self.assertFalse(any("STM32" in text and "升级工具" in text for text in texts))
        self.assertFalse(self.window.logo.pixmap().isNull())

    def test_every_page_fits(self):
        """缩小后各页面仍保留所有输入及按钮，且没有超出可见窗口边界。"""
        for index in range(self.window.pages.count()):
            self.window.pages.setCurrentIndex(index)
            self.app.processEvents()
            self.assertEqual((self.window.width(), self.window.height()), (320, 460))
            self.assertEqual(self.window.logo.isVisible(), index == 0)
            page = self.window.pages.currentWidget()
            for widget in page.findChildren(QWidget):
                if not isinstance(widget, (QPushButton, QLineEdit, QLabel)) or not widget.isVisible():
                    continue
                corner = widget.mapTo(self.window, QPoint(0, 0))
                bounds = QRect(corner, widget.size())
                with self.subTest(page=index, control=widget.objectName() or type(widget).__name__):
                    self.assertTrue(self.window.rect().contains(bounds),
                                    f"控件超出窗口：{bounds}")

    def test_original_pixels_used_at_high_dpi(self):
        """每次缩放都从 420px 原图生成 74×DPR 像素，原图缓存不被低清缩略图覆盖。"""
        logo = self.window.logo
        self.assertGreaterEqual(logo._source.width(), 420)
        original = logo._source.cacheKey()
        for ratio in (1.0, 1.5, 2.0, 3.0):
            image = logo.scaled_for_ratio(ratio)
            self.assertEqual(image.width(), round(74 * ratio))
            self.assertEqual(image.devicePixelRatioF(), ratio)
        self.assertEqual(logo._source.cacheKey(), original)
        with patch.object(logo, "devicePixelRatioF", return_value=2.0):
            self.app.sendEvent(logo, QEvent(QEvent.Type.DevicePixelRatioChange))
            # QLabel.pixmap() 会按 Qt 原生屏幕比率重新取样；检查交付给 Qt 的物理图像。
            self.assertEqual(logo._display_pixmap.width(), 148)
            self.assertEqual(logo._display_pixmap.devicePixelRatioF(), 2.0)

    def test_round_remember_checkbox_keeps_signals(self):
        """圆形外观保留标准复选框选中状态、信号以及既有密码记忆控制器。"""
        from PyQt6.QtWidgets import QCheckBox
        box = self.window.remember_password
        self.assertIsInstance(box, QCheckBox)
        self.assertIn("border-radius:8px", box.styleSheet())
        values = []
        box.toggled.connect(values.append)
        box.setChecked(True)
        box.setChecked(False)
        self.assertEqual(values, [True, False])


if __name__ == "__main__":
    unittest.main()
