"""云端登录窗口结构回归测试。"""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QPushButton

from app.cloud_auth.service import CloudAuthenticationService
from app.gui.cloud_login_window import CloudLoginWindow
from app.gui.animated_background import AnimatedGradientWidget


class CloudLoginUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_login_actions_are_compact_buttons(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            service = CloudAuthenticationService(data_dir=Path(folder))
            window = CloudLoginWindow(service, lambda _session: None, Path("missing.png"))
            texts = {button.text() for button in window.findChildren(QPushButton)}
            self.assertTrue({
                "在线登录", "离线登录", "注册账号", "忘记密码",
                "下载许可证", "导入许可证",
            }.issubset(texts))
            self.assertEqual(window.pages.count(), 3)
            self.assertEqual((window.width(), window.height()), (410, 590))
            self.assertTrue(window.windowFlags() & Qt.WindowType.FramelessWindowHint)
            self.assertIsInstance(window.centralWidget(), AnimatedGradientWidget)
            window.close()


if __name__ == "__main__":
    unittest.main()
