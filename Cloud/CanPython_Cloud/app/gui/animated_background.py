"""Cloud 登录窗口的动态渐变背景，与 Local 版保持同一视觉语言。"""

from __future__ import annotations

import math

from PyQt6.QtCore import QElapsedTimer, QTimer, Qt
from PyQt6.QtGui import QColor, QPainter, QRadialGradient
from PyQt6.QtWidgets import QWidget


def animation_timing(refresh_rate: float) -> tuple[int, int]:
    """把屏幕刷新率限制到60~144 FPS，避免无意义占用CPU。"""
    if not math.isfinite(refresh_rate) or refresh_rate <= 0:
        refresh_rate = 60.0
    target_fps = min(144, max(60, round(refresh_rate)))
    return target_fps, max(1, round(1000 / target_fps))


def light_layer_centers(width: int, height: int, seconds: float):
    """计算粉、紫、蓝三层柔光随时间移动的中心。"""
    return (
        (width * (0.5 + 0.38 * math.sin(seconds * 0.62)),
         height * (0.5 + 0.34 * math.cos(seconds * 0.50))),
        (width * (0.5 + 0.43 * math.cos(seconds * 0.48 + 1.4)),
         height * (0.5 + 0.32 * math.sin(seconds * 0.56 + 2.0))),
        (width * (0.5 + 0.40 * math.sin(seconds * 0.52 + 2.6)),
         height * (0.5 + 0.38 * math.cos(seconds * 0.44 + 0.8))),
    )


class AnimatedGradientWidget(QWidget):
    """只负责动态背景绘制，不包含任何账号或认证业务逻辑。"""

    def __init__(self) -> None:
        """初始化 AnimatedGradientWidget，保存依赖并建立默认状态。"""
        super().__init__()
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.update)
        _, interval = animation_timing(60.0)
        self.timer.setInterval(interval)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """组件显示时启动所需的界面刷新。"""
        self.timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """组件隐藏时暂停不再需要的界面更新。"""
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """绘制当前自定义界面背景。"""
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # 浅雾蓝作为底色，粉紫柔光略提高饱和度和透明度，使画面更柔美但不刺眼。
        painter.fillRect(self.rect(), QColor(216, 237, 253))
        colors = (
            QColor(247, 174, 220, 152),
            QColor(222, 198, 250, 118),
            QColor(188, 226, 252, 88),
        )
        radius = max(self.width(), self.height()) * 0.72
        for center, color in zip(
            light_layer_centers(self.width(), self.height(), self._elapsed.elapsed() / 1000),
            colors,
        ):
            gradient = QRadialGradient(center[0], center[1], radius)
            gradient.setColorAt(0.0, color)
            edge = QColor(color)
            edge.setAlpha(0)
            gradient.setColorAt(1.0, edge)
            painter.fillRect(self.rect(), gradient)
