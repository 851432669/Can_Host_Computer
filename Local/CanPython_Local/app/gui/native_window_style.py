"""原生窗口外观适配：只使用已存在的句柄，不在主窗口构造期间强制创建 HWND。"""
import sys
from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtWidgets import QApplication


def _set_attribute(window, attribute, value):
    """由外观监听器调用 Windows DWM；不支持的平台或属性保留系统默认行为。"""
    app = QApplication.instance()
    if sys.platform != "win32" or app is None or app.platformName() != "windows":
        return
    # effectiveWinId 只查询现有句柄；不能使用会提前创建原生窗口的 winId。
    handle = window.effectiveWinId()
    if not handle:
        return
    try:
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
        api.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        api.restype = ctypes.c_long
        number = ctypes.c_uint(value)
        api(int(handle), attribute, ctypes.byref(number), ctypes.sizeof(number))
    except (AttributeError, OSError):
        pass


class NativeWindowStyle(QObject):
    """theme 注册到主窗口：句柄自然创建后着色，首帧完成后恢复系统窗口动画。"""

    def __init__(self, window):
        """安装局部事件监听，不显示窗口，也不操作其他应用或全局动画设置。"""
        super().__init__(window)
        self.window = window
        self._painted = False
        self._restore = QTimer(self)
        self._restore.setSingleShot(True)
        self._restore.timeout.connect(self._restore_animation)
        window.installEventFilter(self)
        self._apply()

    def _apply(self):
        """窗口已有句柄才设置颜色；首次显示暂关过渡，避免小标题栏展开动画。"""
        # COLORREF 为 0x00BBGGRR；35/36 为标题栏背景/文字，3 为禁用过渡动画。
        _set_attribute(self.window, 35, 0x00F6F5F5)
        _set_attribute(self.window, 36, 0x003C3127)
        if not self._painted:
            _set_attribute(self.window, 3, 1)

    def _restore_animation(self):
        """首帧绘制返回事件循环后恢复动画；后续最小化、最大化仍沿用系统行为。"""
        _set_attribute(self.window, 3, 0)

    def prepare_show(self):
        """开场边框恢复前重置首帧状态，阻止系统从默认小标题栏展开窗口。"""
        self._restore.stop()
        self._painted = False
        self._apply()

    def eventFilter(self, watched, event):  # noqa: N802 - Qt 接口
        """自然建窗时应用外观，绘制事件只调度后续操作，不吞掉原始事件。"""
        if event.type() == QEvent.Type.WinIdChange:
            self._apply()
        elif event.type() == QEvent.Type.Paint and not self._painted:
            self._painted = True
            self._restore.start(0)
        return False
