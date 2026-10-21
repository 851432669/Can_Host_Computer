"""Cloud 登录页的轻量动态渐变背景。"""

from __future__ import annotations

from PyQt6.QtCore import QElapsedTimer, QEvent, QRectF, QTimer, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from ..gradient_mesh import animation_timing, load_gradient_mesh


class AnimatedGradientWidget(QWidget):
    """每帧只更新 13×19 颜色网格，由 Qt 平滑放大至实际窗口尺寸。"""

    def __init__(self, parent: QWidget | None = None, *, corner_radius: float = 0.0) -> None:
        super().__init__(parent)
        self._mesh = load_gradient_mesh()
        self._corner_radius = corner_radius
        self._position_seconds = 0.0
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._last_tick_ms = 0
        self._image = QImage()
        self._screen_signal_connected = False
        self._watched_window: QWidget | None = None
        self._application_active = (
            QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive
        )
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._advance)
        application = QGuiApplication.instance()
        if application is not None:
            application.applicationStateChanged.connect(self._on_application_state_changed)
        self._update_image()

    def _update_image(self) -> None:
        """复制小图像以持有内存；后续 paintEvent 不重复插值或分配大图层。"""
        rgba = self._mesh.rgba_at(self._position_seconds)
        self._image = QImage(
            rgba, self._mesh.width, self._mesh.height,
            self._mesh.width * 4, QImage.Format.Format_RGBA8888,
        ).copy()

    def set_animation_time(self, seconds: float) -> None:
        """设置预览相位；供界面截图及回归验证调用，不参与 CAN 业务。"""
        self._position_seconds = seconds % self._mesh.cycle_seconds
        self._last_tick_ms = self._elapsed.elapsed()
        self._update_image()
        self.update()

    def _advance(self) -> None:
        """按真实经过时间推进动画，避免不同刷新率改变播放速度。"""
        now = self._elapsed.elapsed()
        self._position_seconds = (
            self._position_seconds + (now - self._last_tick_ms) / 1000.0
        ) % self._mesh.cycle_seconds
        self._last_tick_ms = now
        self._update_image()
        self.update()

    def _configure_timer_for_screen(self, screen=None) -> None:
        """切换屏幕时调整绘制节奏，图像放大自动适配高 DPI。"""
        screen = screen or self.screen()
        refresh_rate = screen.refreshRate() if screen is not None else 60.0
        self.timer.setInterval(animation_timing(refresh_rate)[1])

    def _sync_animation_state(self) -> None:
        """仅在可见、未最小化且应用处于前台时绘制，暂停期间保留当前相位。"""
        should_run = (self.isVisible() and not self.window().isMinimized()
                      and self._application_active)
        if should_run and not self.timer.isActive():
            self._last_tick_ms = self._elapsed.elapsed()
            self.timer.start()
        elif not should_run and self.timer.isActive():
            self.timer.stop()

    def _on_application_state_changed(self, state) -> None:
        """由应用状态信号控制后台暂停。"""
        self._application_active = state == Qt.ApplicationState.ApplicationActive
        self._sync_animation_state()

    def _on_screen_changed(self, screen) -> None:
        self._configure_timer_for_screen(screen)

    def showEvent(self, event) -> None:
        """同时监听顶层窗口的最小化，支持作为 MainWindow 的子控件使用。"""
        super().showEvent(event)
        window = self.window()
        if window is not self._watched_window:
            if self._watched_window is not None:
                self._watched_window.removeEventFilter(self)
            window.installEventFilter(self)
            self._watched_window = window
        self._configure_timer_for_screen()
        handle = window.windowHandle()
        if handle is not None and not self._screen_signal_connected:
            handle.screenChanged.connect(self._on_screen_changed)
            self._screen_signal_connected = True
        self._sync_animation_state()

    def hideEvent(self, event) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is self._watched_window and event.type() == QEvent.Type.WindowStateChange:
            self._sync_animation_state()
        return super().eventFilter(watched, event)

    def paintEvent(self, event) -> None:
        """在控件后方绘制颜色场；布局、输入焦点和鼠标事件仍由 Qt 管理。"""
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        path = QPainterPath()
        if self._corner_radius:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect.adjust(.5, .5, -.5, -.5)
            path.addRoundedRect(rect, self._corner_radius, self._corner_radius)
            painter.setClipPath(path)
        painter.drawImage(rect, self._image)
        if self._corner_radius:
            painter.setClipping(False)
            painter.setPen(QPen(QColor('#b9c9dc'), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.end()
