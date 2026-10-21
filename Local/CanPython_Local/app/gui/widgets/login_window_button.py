"""登录页无边框窗口按钮；矢量绘制最小化/关闭符号，避免系统小图帧放大后发糊。"""
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QPushButton


class LoginWindowButton(QPushButton):
    """只负责按钮外观与既有窗口槽函数接线，保留标准按钮的点击和键盘行为。"""

    def __init__(self, action, callback, parent=None):
        """登录外壳指定 minimize 或 close，并注入 showMinimized/close 回调。"""
        super().__init__(parent)
        self.action = action
        self.setObjectName("closeButton" if action == "close" else "windowButton")
        self.setAccessibleName("关闭" if action == "close" else "最小化")
        self.setToolTip(self.accessibleName())
        self.clicked.connect(callback)

    def paintEvent(self, event):
        """先绘制悬停背景和焦点，再按实际 DPI 绘制细线符号，不依赖位图资源。"""
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#ffffff" if self.underMouse() and self.action == "close"
                                   else "#526171"), 1.0))
        x, y = self.width() / 2, self.height() / 2
        if self.action == "close":
            painter.drawLine(QPointF(x - 3.5, y - 3.5), QPointF(x + 3.5, y + 3.5))
            painter.drawLine(QPointF(x + 3.5, y - 3.5), QPointF(x - 3.5, y + 3.5))
        else:
            painter.drawLine(QPointF(x - 4, y + 2), QPointF(x + 4, y + 2))
        painter.end()
