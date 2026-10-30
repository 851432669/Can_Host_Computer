"""品牌开场层的真实 Qt 交接测试；只创建合成窗口，不使用账号库或 CAN。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow

from app.gui.opening_assets import OpeningAssets
from app.gui.opening_overlay import OpeningOverlay
from app.gui.opening_native_frame import windows_backend
from app.gui.resources import gui_asset_path
from app.gui.window_transition import show_ready_window


class OpeningOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.login = QMainWindow()
        self.window = QMainWindow()
        self.workspace = QLabel("工作台不应提前露出")
        self.workspace.setStyleSheet("background: #ffffff; color: #000000")
        self.window.setCentralWidget(self.workspace)
        self.window.resize(960, 640)
        self.flags = self.window.windowFlags()

    def tearDown(self):
        self.window.close()
        self.login.close()
        self.window.deleteLater()
        self.login.deleteLater()
        QTest.qWait(5)

    def test_login_handoff_covers_first_frame_without_extra_window(self):
        """工作台首帧被浅色片头覆盖；没有新增顶层窗口，登录页首帧之后关闭。"""
        self.login.show()
        ready = Mock()
        transition = show_ready_window(self.window, self.login, ready)
        overlay = self.window.findChild(OpeningOverlay)
        self.assertIsNotNone(transition)
        self.assertIsNotNone(overlay)
        self.assertFalse(overlay.isWindow())
        if windows_backend():
            self.assertEqual(self.window.windowFlags(), self.flags)
        else:
            self.assertTrue(self.window.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(self.login.isVisible())
        QTest.qWait(30)
        self.assertFalse(self.login.isVisible())
        ready.assert_called_once_with()
        self.assertTrue(overlay._timer.isActive())
        self.assertFalse(self.workspace.isEnabled())
        self.assertEqual(self.window.grab().toImage().pixelColor(480, 320).name(), "#e7ecf2")

    def test_keyboard_skip_restores_workspace_after_fade(self):
        """重复跳过只淡出一次，恢复交互后没有后台计时器。"""
        overlay = OpeningOverlay(self.window)
        self.window.show()
        overlay.start()
        QTest.keyClick(overlay, Qt.Key.Key_Escape)
        overlay.finish()
        self.assertTrue(overlay._ending)
        self.assertFalse(overlay._timer.isActive())
        self.assertFalse(self.workspace.isEnabled())
        QTest.qWait(260)
        self.assertTrue(self.workspace.isEnabled())
        self.assertIsNone(self.window.findChild(OpeningOverlay))
        self.assertEqual(self.window.windowFlags(), self.flags)
        self.assertEqual((self.window.width(), self.window.height()), (960, 640))

    def test_mouse_skip(self):
        overlay = OpeningOverlay(self.window)
        self.window.show()
        overlay.start()
        QTest.mouseClick(overlay, Qt.MouseButton.LeftButton)
        QTest.qWait(260)
        self.assertTrue(self.workspace.isEnabled())

    def test_natural_completion_uses_elapsed_time(self):
        """模拟调度慢于片长，仍按真实时间结束，不延长播放。"""
        overlay = OpeningOverlay(self.window)
        self.window.show()
        overlay._clock = Mock()
        overlay._clock.elapsed.return_value = 5840
        overlay._advance()
        QTest.qWait(260)
        self.assertTrue(self.workspace.isEnabled())

    def test_resize_keeps_overlay_covering_client_area(self):
        overlay = OpeningOverlay(self.window)
        self.window.show()
        self.window.resize(1100, 720)
        self.app.processEvents()
        self.assertEqual(overlay.geometry(), self.window.rect())

    def test_close_during_playback_releases_resource_and_timer(self):
        """动画中退出不会稍后回调并重新打开工作台。"""
        overlay = OpeningOverlay(self.window)
        self.window.show()
        overlay.start()
        self.window.close()
        self.assertFalse(overlay._active)
        self.assertFalse(overlay._timer.isActive())
        QTest.qWait(30)
        self.assertFalse(self.window.isVisible())

    def test_missing_or_broken_asset_preserves_handoff(self):
        """素材丢失/损坏只取消动效，认证后的工作台仍完成首帧交接。"""
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.zip"
            for content in (None, b"invalid archive"):
                if content is not None:
                    broken.write_bytes(content)
                with patch("app.gui.opening_overlay.gui_asset_path", return_value=broken):
                    self.login.show()
                    ready = Mock()
                    show_ready_window(self.window, self.login, ready)
                    QTest.qWait(30)
                    ready.assert_called_once_with()
                    self.assertFalse(self.login.isVisible())
                    self.assertTrue(self.workspace.isEnabled())
                    self.assertIsNone(self.window.findChild(OpeningOverlay))

    def test_corrupt_scene_image_does_not_disable_workspace(self):
        """容器有效但图像损坏时，在修改边框和交互状态之前降级。"""
        from zipfile import ZipFile
        import json
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scene.dat"
            with ZipFile(path, "w") as archive:
                archive.writestr("manifest.json", json.dumps({"format": "WISDOM_OPENING_SCENE_V2"}))
                archive.writestr("background.png", b"bad png")
            overlay = OpeningOverlay(self.window, path)
            self.assertFalse(overlay.available)
            self.assertTrue(self.workspace.isEnabled())
            self.assertEqual(self.window.windowFlags(), self.flags)

    def test_disabled_workspace_is_not_enabled_by_animation(self):
        self.workspace.setEnabled(False)
        overlay = OpeningOverlay(self.window)
        self.window.show()
        overlay.finish()
        QTest.qWait(260)
        self.assertFalse(self.workspace.isEnabled())

    def test_direct_window_show_does_not_play_opening(self):
        """只有从登录页交接才播放，独立打开目标窗口沿用原行为。"""
        show_ready_window(self.window)
        QTest.qWait(30)
        self.assertIsNone(self.window.findChild(OpeningOverlay))

    def test_center_and_original_size_survive_border_restoration(self):
        """动画和恢复后的工作台均在可用屏幕正中，客户区尺寸不因动画改变。"""
        self.window.resize(1280, 800)
        show_ready_window(self.window, self.login)
        QTest.qWait(30)
        overlay = self.window.findChild(OpeningOverlay)
        screen_center = self.window.screen().availableGeometry().center()
        if not windows_backend():
            self.assertLessEqual((self.window.frameGeometry().center() - screen_center).manhattanLength(), 2)
        overlay.finish()
        QTest.qWait(260)
        self.assertEqual((self.window.width(), self.window.height()), (1280, 800))
        if not windows_backend():
            self.assertLessEqual((self.window.frameGeometry().center() - screen_center).manhattanLength(), 2)



if __name__ == "__main__":
    unittest.main()
