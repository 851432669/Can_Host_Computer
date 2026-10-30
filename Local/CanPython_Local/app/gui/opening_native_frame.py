"""仅修改本进程窗口的非客户区样式；不销毁 HWND，不改变 Qt 窗口类型。"""
import ctypes
import sys
from ctypes import wintypes

from PyQt6.QtWidgets import QApplication

FRAME_BITS = 0x00C40000  # WS_CAPTION | WS_THICKFRAME


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def windows_backend():
    """离屏或其他平台不触碰 Windows API，保留 Qt 的通用实现。"""
    app = QApplication.instance()
    return sys.platform == "win32" and app is not None and app.platformName() == "windows"


class NativeFrame:
    """OpeningWindow 在自然建窗后使用，保存/恢复标题栏及缩放边框位。"""

    def __init__(self, window, size):
        self.window, self.size = window, size
        self.saved = None
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.api.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        self.api.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        self.api.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        self.api.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        self.api.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        self.api.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.api.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        self.api.MonitorFromWindow.restype = wintypes.HANDLE
        self.api.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        self.api.AdjustWindowRectExForDpi.argtypes = [ctypes.POINTER(wintypes.RECT),
            wintypes.DWORD, wintypes.BOOL, wintypes.DWORD, wintypes.UINT]
        self.api.GetDpiForWindow.argtypes = [wintypes.HWND]
        self.api.GetDpiForWindow.restype = wintypes.UINT

    def apply(self, restore=False):
        """SWP_FRAMECHANGED 立即重算真正的非客户区，而不是只恢复 Qt 标志。"""
        handle = self.window.effectiveWinId()
        if not handle:
            return
        handle = int(handle)
        style = self.api.GetWindowLongPtrW(handle, -16)
        if self.saved is None:
            self.saved = style
        style = (style & ~FRAME_BITS) | ((self.saved & FRAME_BITS) if restore else 0)
        self.api.SetWindowLongPtrW(handle, -16, style)
        ratio = self.window.devicePixelRatioF()
        rect = wintypes.RECT(0, 0, round(self.size.width() * ratio),
                             round(self.size.height() * ratio))
        extended = self.api.GetWindowLongPtrW(handle, -20)
        self.api.AdjustWindowRectExForDpi(ctypes.byref(rect), style, False, extended,
                                        self.api.GetDpiForWindow(handle))
        # 保留位置和激活状态，仅同步外框尺寸并强制刷新非客户区。
        self.api.SetWindowPos(handle, None, 0, 0, rect.right - rect.left,
                              rect.bottom - rect.top, 0x0036)
        self.center()

    def center(self):
        """使用真实外框与物理工作区居中；空间不足时确保标题栏留在屏幕内。"""
        handle = self.window.effectiveWinId()
        if not handle:
            return
        handle = int(handle)
        rect, monitor = wintypes.RECT(), MonitorInfo()
        monitor.size = ctypes.sizeof(monitor)
        if not self.api.GetWindowRect(handle, ctypes.byref(rect)):
            return
        identifier = self.api.MonitorFromWindow(handle, 2)
        if not self.api.GetMonitorInfoW(identifier, ctypes.byref(monitor)):
            return
        width, height = rect.right - rect.left, rect.bottom - rect.top
        area = monitor.work
        x = max(area.left, (area.left + area.right - width) // 2)
        y = max(area.top, (area.top + area.bottom - height) // 2)
        self.api.SetWindowPos(handle, None, x, y, 0, 0, 0x0015)
