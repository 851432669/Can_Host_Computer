"""Windows 非客户区真实回归；样式位恢复并不等于标题栏和拖动区域已经恢复。"""
import ctypes
from ctypes import wintypes
import unittest
from unittest.mock import Mock

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow

from app.gui.theme import style_native_title_bar
from app.gui.opening_native_frame import MonitorInfo, windows_backend
from app.gui.opening_overlay import OpeningOverlay
from app.gui.window_transition import show_ready_window


class EventProbe(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.events = []
        self.exposures = []
        window.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        self.events.append(event.type())
        if event.type() == QEvent.Type.Show:
            self.exposures.append((watched.windowOpacity(), watched.size()))
        return False


class OpeningNativeFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        if not windows_backend():
            self.skipTest("需要 QT_QPA_PLATFORM=windows 验证实际非客户区")
        self.login, self.window = QMainWindow(), QMainWindow()
        self.window.resize(960, 640)
        self.window.setCentralWidget(QLabel("临时窗口，不登录、不连接 CAN"))
        style_native_title_bar(self.window)
        self.probe = EventProbe(self.window)
        self.login.show()
        show_ready_window(self.window, self.login)
        QTest.qWait(50)
        self.overlay = self.window.findChild(OpeningOverlay)
        self.frame = self.overlay._chrome.native
        self.handle = int(self.window.effectiveWinId())
        self.api = self.frame.api
        self.api.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self.api.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.api.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                         wintypes.WPARAM, wintypes.LPARAM]
        self.api.SendMessageW.restype = ctypes.c_ssize_t

    def tearDown(self):
        if hasattr(self, "window"):
            self.window.close()
            self.login.close()
            self.window.deleteLater()
            self.login.deleteLater()
            QTest.qWait(10)

    def assert_native_caption(self):
        """检查真实客户区顶边及 WM_NCHITTEST，不能仅比较 Qt flags。"""
        rect, client = wintypes.RECT(), wintypes.POINT(0, 0)
        self.api.GetWindowRect(self.handle, ctypes.byref(rect))
        self.api.ClientToScreen(self.handle, ctypes.byref(client))
        self.assertGreater(client.y - rect.top, 10)
        point = ((rect.top + 20) & 0xFFFF) << 16 | ((rect.left + 100) & 0xFFFF)
        self.assertEqual(self.api.SendMessageW(self.handle, 0x84, 0, point), 2)
        self.assertEqual(self.api.GetWindowLongPtrW(self.handle, -16) & 0x00C00000,
                         0x00C00000)

    def test_skip_restores_real_caption_without_recreating_or_hiding_window(self):
        self.assertEqual(self.api.GetWindowLongPtrW(self.handle, -16) & 0x00C00000, 0)
        self.probe.events.clear()
        self.overlay.finish()
        QTest.qWait(280)
        self.assertEqual(int(self.window.effectiveWinId()), self.handle)
        self.assertNotIn(QEvent.Type.Hide, self.probe.events)
        self.assertNotIn(QEvent.Type.Show, self.probe.events)
        self.assertNotIn(QEvent.Type.WinIdChange, self.probe.events)
        self.assert_native_caption()

    def test_first_native_show_is_transparent_until_full_frame_ready(self):
        self.assertEqual(len(self.probe.exposures), 1)
        opacity, size = self.probe.exposures[0]
        self.assertEqual(opacity, 0)
        self.assertEqual(size, self.window.size())
        self.assertEqual(self.window.windowOpacity(), 1)
        self.assertFalse(self.login.isVisible())

    def test_natural_end_restores_caption_and_keeps_client_resolution(self):
        self.overlay._clock = Mock()
        self.overlay._clock.elapsed.return_value = 5840
        self.overlay._advance()
        QTest.qWait(280)
        self.assert_native_caption()
        client = wintypes.RECT()
        self.api.GetClientRect(self.handle, ctypes.byref(client))
        ratio = self.window.devicePixelRatioF()
        self.assertEqual((client.right, client.bottom), (round(960 * ratio), round(640 * ratio)))

    def test_titlebar_is_visible_and_real_outer_frame_centered(self):
        self.overlay.finish()
        QTest.qWait(280)
        rect, monitor = wintypes.RECT(), MonitorInfo()
        monitor.size = ctypes.sizeof(monitor)
        self.api.GetWindowRect(self.handle, ctypes.byref(rect))
        self.api.GetMonitorInfoW(self.api.MonitorFromWindow(self.handle, 2), ctypes.byref(monitor))
        area = monitor.work
        self.assertGreaterEqual(rect.top, area.top)
        self.assertLessEqual(abs((rect.left + rect.right) - (area.left + area.right)), 2)
        self.assertLessEqual(abs((rect.top + rect.bottom) - (area.top + area.bottom)), 2)

    def test_close_does_not_show_another_window(self):
        self.probe.events.clear()
        self.window.close()
        QTest.qWait(40)
        self.assertFalse(self.window.isVisible())
        self.assertNotIn(QEvent.Type.Show, self.probe.events)


if __name__ == "__main__":
    unittest.main()
