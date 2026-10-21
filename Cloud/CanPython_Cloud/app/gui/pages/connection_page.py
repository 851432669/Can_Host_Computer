"""CAN连接配置和历史烧录使用日志页面。"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import BITRATE_OPTIONS_KBPS, bitrate_label, gui_interface_names
from ..widgets import UsageHistoryWidget
from ..widgets.device_status_card import DeviceStatusCard
from ..widgets.flat_combo_box import FlatComboBox
from ...devices.targets import TARGET_OPTIONS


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
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        title = QLabel("CAN硬件连接")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        connection = QGroupBox("连接参数")
        grid = QGridLayout(connection)
        self.interface = FlatComboBox()
        self.interface.addItems(gui_interface_names())
        self.channel = FlatComboBox()
        self.channel.setEditable(False)
        self.bitrate = FlatComboBox()
        self.bitrate.addItems([bitrate_label(value) for value in BITRATE_OPTIONS_KBPS])
        self.bitrate.setCurrentText("125 kbps")
        # 目标配置由设备目录提供；未完成Boot/App适配的型号仅展示，不允许选择。
        self.target_device = FlatComboBox()
        for option in TARGET_OPTIONS:
            self.target_device.addItem(option.label, option.key)
            self.target_device.model().item(self.target_device.count() - 1).setEnabled(option.supported)
        self.target_device.setToolTip("自动读取设备信息；手动选择不能代替实际型号校验")
        self.connect_button = QPushButton("连接并识别")
        # 专用样式由 theme 管理，只恢复设备连接按钮亮蓝色，不影响日期确认等按钮。
        self.connect_button.setObjectName("connectDeviceButton")
        self.connect_button.setMinimumWidth(130)
        # 局部样式避免外层通用按钮30px规则压缩跨两行的连接入口。
        self.connect_button.setStyleSheet("min-height:72px;")
        self.connect_button.clicked.connect(connect_requested)
        grid.addWidget(QLabel("CAN适配器"), 0, 0)
        grid.addWidget(self.interface, 0, 1)
        grid.addWidget(QLabel("通道"), 0, 2)
        grid.addWidget(self.channel, 0, 3)
        grid.addWidget(QLabel("目标设备"), 1, 0)
        grid.addWidget(self.target_device, 1, 1)
        grid.addWidget(QLabel("波特率"), 1, 2)
        grid.addWidget(self.bitrate, 1, 3)
        grid.addWidget(self.connect_button, 0, 4, 2, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addWidget(connection)

        # 两个页面共享卡片实现；稳定属性名仍供既有轮询控制器及测试调用。
        self.device_card = DeviceStatusCard()
        self.connection_status = self.device_card.connection_status
        self.mode_status = self.device_card.mode_status
        self.auto_recovery_status = self.device_card.auto_recovery_status
        self.hardware_status = self.device_card.hardware_status
        layout.addWidget(self.device_card)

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
