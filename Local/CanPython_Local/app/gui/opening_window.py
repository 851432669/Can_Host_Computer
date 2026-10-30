"""开场期间隐藏同一个主窗口的边框，结束后按原尺寸居中恢复工作台。"""
from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtWidgets import QApplication
from .opening_native_frame import NativeFrame, windows_backend


def center_window(window, screen=None):
    """使用登录所在显示器的可用区域，兼容副屏及任务栏占位。"""
    screen = screen or window.screen() or QApplication.primaryScreen()
    if screen is not None:
        frame = window.frameGeometry()
        frame.moveCenter(screen.availableGeometry().center())
        window.move(frame.topLeft())


class OpeningWindow(QObject):
    """OpeningOverlay 持有外观快照；仅切换边框，不改变工作台分辨率。"""

    def __init__(self, window, screen=None):
        super().__init__(window)
        self.window = window
        self.flags = window.windowFlags()
        self.size = window.size()
        self.screen = screen or window.screen()
        self._restored = False
        center_window(window, self.screen)
        self.native = NativeFrame(window, self.size) if windows_backend() else None
        if self.native is not None:
            window.installEventFilter(self)
            self.native.apply()
        else:
            window.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
            center_window(window, self.screen)

    def eventFilter(self, watched, event):  # noqa: N802
        """句柄自然创建后、窗口可见之前去掉非客户区，避免隐式提前建窗。"""
        if event.type() == QEvent.Type.WinIdChange and not self._restored:
            self.native.apply()
        return False

    def center(self):
        """首帧交接后再次按真实外框落位，消除 Qt 首次显示的默认位置修正。"""
        if self.native is not None:
            self.native.center()
        else:
            center_window(self.window, self.screen)

    def restore(self, visible):
        """正常结束才重新显示；用户关闭时只复原外观，不复活已经关闭的窗口。"""
        if self._restored:
            return
        self._restored = True
        window = self.window
        if self.native is not None:
            window.removeEventFilter(self)
            listener = getattr(window, "_native_window_style", None)
            if listener is not None:
                listener.prepare_show()
            self.native.apply(restore=True)
            return
        minimized = window.isMinimized()
        window.setWindowFlags(self.flags)
        window.resize(self.size)
        center_window(window, self.screen)
        if visible:
            # flags 改变会隐藏窗口；先布好原尺寸，再恢复显示，避免默认小窗展开。
            listener = getattr(window, "_native_window_style", None)
            if listener is not None:
                listener.prepare_show()
            window.showMinimized() if minimized else window.show()
            center_window(window, self.screen)
