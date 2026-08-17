"""带右上角未读红点的消息中心按钮。"""

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QLabel, QPushButton, QWidget


class NotificationButton(QWidget):
    """提供 NotificationButton 对应的桌面界面组件。"""
    def __init__(self, icon: QIcon, clicked, parent=None):
        """初始化 NotificationButton，保存依赖并建立默认状态。"""
        super().__init__(parent)
        self.setMinimumHeight(36)
        self.button = QPushButton("消息中心", self)
        self.button.setIcon(icon)
        self.button.setIconSize(QSize(20, 20))
        self.button.clicked.connect(clicked)
        self.badge = QLabel("", self)
        self.badge.setFixedSize(10, 10)
        self.badge.setStyleSheet("background:#e53935;border-radius:5px;")
        self.badge.hide()

    def set_unread(self, count: int) -> None:
        """更新set unread相关数据或处理结果。"""
        self.badge.setVisible(count > 0)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """窗口尺寸变化后重新计算子控件布局。"""
        self.button.setGeometry(self.rect())
        self.badge.move(max(0, self.width() - 15), 3)
        super().resizeEvent(event)
