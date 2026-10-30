"""已认证主窗口内的品牌开场层；不创建独立窗口，不参与认证或设备操作。"""
from PyQt6.QtCore import QElapsedTimer, QEvent, QPropertyAnimation, QTimer, Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QWidget

from .opening_assets import ASSET_ERRORS, OpeningAssets
from .opening_scene import OpeningScene
from .opening_window import OpeningWindow
from .opening_palette import EXIT_DURATION_MS, color, exit_amount, window_palette
from .resources import gui_asset_path


class OpeningOverlay(QWidget):
    """首帧交接层创建，登录页关闭后播放；完成/跳过后恢复原工作区。"""

    def __init__(self, window, path=None, screen=None, palette=None):
        super().__init__(window)
        self.setObjectName("openingOverlay")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self._active = False
        self._ending = False
        self._time_ms = 0
        self._exit_ms = 0
        self._palette = palette if palette is not None else window_palette(window).key
        self._workspace = window.centralWidget()
        self._was_enabled = self._workspace.isEnabled() if self._workspace else True
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._advance)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(1.0)
        self.setGraphicsEffect(self._effect)
        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(200)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self._dispose)
        try:
            self._assets = OpeningAssets(path or gui_asset_path("opening_frames.dat"), self._palette)
            self._scene = OpeningScene(self._assets)
        except ASSET_ERRORS:
            return
        self._chrome = OpeningWindow(window, screen)
        self._active = True
        if self._workspace:
            self._workspace.setEnabled(False)
        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()

    @property
    def available(self):
        """缺少或损坏资源时让原首帧交接直接显示工作台。"""
        return self._active

    def start(self):
        """由 WindowTransition 的首帧回调启动，避免初始化时间消耗动画进度。"""
        if not self._active or self._clock.isValid():
            return
        self._chrome.center()
        self.setFocus()
        self._clock.start()
        self._timer.start()

    def _advance(self):
        """入场时钟不变；自然结束先回落到浅底，再用原交接淡出显露工作台。"""
        elapsed = self._clock.elapsed()
        self._time_ms = min(elapsed, self._assets.duration_ms)
        self._exit_ms = max(0, elapsed - self._assets.duration_ms)
        if self._exit_ms >= EXIT_DURATION_MS:
            self.finish()
            return
        self.update()

    def finish(self):
        """结束或跳过只触发一次淡出；工作台在淡出完成前保持不可操作。"""
        if not self._active or self._ending:
            return
        self._ending = True
        self._timer.stop()
        self._fade.start()

    def _dispose(self):
        """主窗口关闭/隐藏时直接清理，不留下后台播放和延迟交接。"""
        if not self._active:
            return
        self._active = False
        self._timer.stop()
        self._fade.stop()
        window = self.parentWidget()
        visible = window.isVisible()
        window.removeEventFilter(self)
        if self._workspace:
            self._workspace.setEnabled(self._was_enabled)
        self.hide()
        self._chrome.restore(visible)
        if self._workspace and window.isVisible():
            self._workspace.setFocus()
        self.deleteLater()

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(watched.rect())
        elif event.type() == QEvent.Type.Hide and not watched.isMinimized():
            self._dispose()
        return False

    def paintEvent(self, event):  # noqa: N802
        if not self._active:
            return
        painter = QPainter(self)
        self._scene.paint(painter, self.rect(), self._time_ms, self._exit_ms)
        painter.setPen(color(self._assets.palette.font, 150 * (1 - exit_amount(self._exit_ms))))
        painter.drawText(self.rect().adjusted(20, 20, -20, -20),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                         "点击或按 Esc / 空格跳过")

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.finish()
        event.accept()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Space,
                           Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.finish()
        event.accept()
