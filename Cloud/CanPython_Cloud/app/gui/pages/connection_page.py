"""CAN连接配置和历史烧录使用日志页面。"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import BITRATE_OPTIONS_KBPS, INTERFACES, bitrate_label
from ..widgets import UsageHistoryWidget


class ConnectionPage(QWidget):
    """只负责连接页控件和历史表格展示，不直接访问CAN或SQLite。"""

    def __init__(
        self,
        connect_requested: Callable[[], None],
        query_history: Callable[[int | None, int | None, str, int, int], dict[str, object]],
    ) -> None:
        """初始化 ConnectionPage，保存依赖并建立默认状态。"""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        title = QLabel("CAN硬件连接")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        connection = QGroupBox("连接参数")
        grid = QGridLayout(connection)
        self.interface = QComboBox()
        self.interface.addItems(INTERFACES.keys())
        self.channel = QComboBox()
        self.channel.setEditable(False)
        self.bitrate = QComboBox()
        self.bitrate.addItems([bitrate_label(value) for value in BITRATE_OPTIONS_KBPS])
        self.bitrate.setCurrentText("125 kbps")
        self.connect_button = QPushButton("连接并读取状态")
        self.connect_button.clicked.connect(connect_requested)
        grid.addWidget(QLabel("硬件"), 0, 0)
        grid.addWidget(self.interface, 0, 1)
        grid.addWidget(QLabel("通道"), 0, 2)
        grid.addWidget(self.channel, 0, 3)
        grid.addWidget(QLabel("波特率"), 1, 0)
        grid.addWidget(self.bitrate, 1, 1)
        grid.addWidget(self.connect_button, 1, 2, 1, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addWidget(connection)

        status = QGroupBox("当前状态")
        status_layout = QVBoxLayout(status)
        self.connection_status = QLabel("未连接")
        self.mode_status = QLabel("当前模式/App：未知")
        self.auto_recovery_status = QLabel("自动恢复：--")
        self.hardware_status = QLabel("STM32硬件信息：未知")
        for label in (
            self.connection_status, self.mode_status,
            self.auto_recovery_status, self.hardware_status,
        ):
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            status_layout.addWidget(label)
        layout.addWidget(status)

        history_box = QGroupBox("使用日志")
        history_layout = QVBoxLayout(history_box)
        self.usage_history = UsageHistoryWidget(query_history)
        # 兼容已有自动化测试和外部界面检查所使用的history属性。
        self.history = self.usage_history.history
        history_layout.addWidget(self.usage_history)
        layout.addWidget(history_box, 1)

    def refresh_history(self, reset_page: bool = False) -> None:
        """刷新日志组合控件，页面本身不接触SQLite。"""
        self.usage_history.refresh(reset_page=reset_page)
