"""登录到工作台的首帧交接；只管理显示时序，不参与认证、CAN 或存储。"""
from PyQt6.QtCore import QEvent, QObject, QTimer


class WindowTransition(QObject):
    """run_gui 创建主窗口后调用；新窗口完成绘制前，保留原登录窗口兜底。"""

    def __init__(self, window, previous=None, on_ready=None):
        """由目标窗口持有监听器及计时器，关闭或销毁时不会遗留延迟交接。"""
        super().__init__(window)
        self.window, self.previous, self.on_ready = window, previous, on_ready
        self._done = False
        self._after_paint = QTimer(self)
        self._after_paint.setSingleShot(True)
        self._after_paint.timeout.connect(self._complete)
        window.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802 - Qt 接口
        """首个 Paint 返回后才交接；用户提前关闭目标窗口时取消，保留登录页。"""
        if event.type() == QEvent.Type.Paint and not self._done:
            if not self._after_paint.isActive():
                self._after_paint.start(0)
        elif event.type() == QEvent.Type.Close:
            self._done = True
            self._after_paint.stop()
            self.window.removeEventFilter(self)
        return False

    def _complete(self):
        """事件循环继续后关闭旧窗口一次；没有可见首帧时不提前关闭登录页。"""
        if self._done or not self.window.isVisible():
            return
        self._done = True
        self.window.removeEventFilter(self)
        if self.previous is not None:
            self.previous.close()
        if self.on_ready is not None:
            self.on_ready()
        self.previous = self.on_ready = None
        self.deleteLater()


def show_ready_window(window, previous=None, on_ready=None):
    """应用入口统一调用：先完成样式/布局，再显示；首帧之后释放登录窗口引用。"""
    window.ensurePolished()
    if window.layout() is not None:
        window.layout().activate()
    transition = WindowTransition(window, previous, on_ready)
    window.show()
    return transition
