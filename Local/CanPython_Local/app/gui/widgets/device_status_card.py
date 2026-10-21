"""连接页和烧录页共用设备卡片；只展示数据，不创建CAN线程或修改设备。"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy,
    QToolButton, QVBoxLayout, QWidget,
)
from ...devices.targets import assess_device
from ...presentation.device_info import device_details, device_version, mode_fields
from .status_text import StatusText


class DeviceStatusCard(QFrame):
    """统一目标配置、模式、App版本、UID与分区详情，不展示内部识别字段。"""

    def __init__(self) -> None:
        """页面创建卡片；保留旧状态接口，实际硬件快照由设备控制器注入。"""
        super().__init__()
        self.setObjectName("deviceStatusCard")
        self.setStyleSheet(
            "QFrame#deviceStatusCard {background:white;border:1px solid #dbe3ec;border-radius:8px;}"
        )
        self._info = {}
        self._mode_version = "--"
        self._raw_mode = "未知"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)
        header = QHBoxLayout()
        title = QLabel("当前设备")
        title.setStyleSheet("font-weight:600;")
        self.connection_status = QLabel("未连接")
        self.connection_status.setTextFormat(Qt.TextFormat.PlainText)
        self.connection_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.connection_status)
        outer.addLayout(header)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.model_value = self._value("连接后查询设备")
        self.mode_value = self._value("未知")
        self.version_value = self._value("--")
        self.auto_recovery_status = StatusText(self, self._show_recovery)
        self.recovery_value = QLabel()
        mode_row = QWidget()
        mode_layout = QHBoxLayout(mode_row)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.addWidget(self.mode_value, 1)
        mode_layout.addWidget(self.recovery_value)
        for row, column, name, value in (
            (0, 0, "目标设备", self.model_value), (0, 2, "当前模式", mode_row),
            (0, 4, "App版本", self.version_value),
        ):
            label = QLabel(name)
            label.setStyleSheet("color:#68788b;")
            grid.addWidget(label, row, column)
            grid.addWidget(value, row, column + 1)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(3, 2)
        grid.setColumnStretch(5, 1)
        outer.addLayout(grid)
        uid_row = QHBoxLayout()
        uid_row.addWidget(QLabel("设备UID"))
        self.uid_value = self._value("--")
        uid_row.addWidget(self.uid_value, 1)
        self.copy_button = QToolButton()
        self.copy_button.setText("复制")
        self.copy_button.setToolTip("复制设备UID")
        self.copy_button.clicked.connect(self._copy_uid)
        uid_row.addWidget(self.copy_button)
        self.details_button = QToolButton()
        self.details_button.setText("详细信息")
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self._toggle_details)
        uid_row.addWidget(self.details_button)
        outer.addLayout(uid_row)
        self.details_value = self._value("")
        self.details_value.setStyleSheet("color:#68788b;")
        self.details_value.hide()
        outer.addWidget(self.details_value)
        self.mode_status = StatusText(self, self._show_mode)
        self.hardware_status = StatusText(self, self._legacy_hardware_text)
        self.mode_status.setText("当前模式/App：未知")
        self.auto_recovery_status.setText("自动恢复：--")
        self.copy_button.setEnabled(False)
        self.show_device_info({})

    @staticmethod
    def _value(text: str) -> QLabel:
        """卡片内部建立可选中、可换行的纯文本值，避免UID长文本撑大窗口。"""
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setMinimumWidth(0)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return label

    def _show_mode(self, raw: str) -> None:
        """文本桥接入口；即时模式变化后清除缺少新应答的旧版本，不隐藏回退状态。"""
        self._raw_mode = raw
        mode, self._mode_version = mode_fields(raw)
        self.mode_value.setText(mode)
        self.mode_value.setToolTip(raw)
        self.version_value.setText(self._mode_version)
        self._show_recovery(self.auto_recovery_status.text())

    def _show_recovery(self, text: str) -> None:
        """倒计时桥接入口；仅Boot且有有效倒计时时显示，App不占据额外一行。"""
        show = self.mode_value.text() == "Boot" and not text.endswith("--")
        self.recovery_value.setText(text if show else "")
        self.recovery_value.setVisible(show)

    def _legacy_hardware_text(self, text: str) -> None:
        """兼容旧控制器清空信号；具体UID/容量不从展示字符串反向解析。"""
        if text.endswith("未知"):
            self.show_device_info({})

    def show_device_info(self, info: dict, selected: str = "auto",
                         simulated: bool = False) -> None:
        """设备控制器注入真实快照；两页使用相同判定，旧协议不能伪报完整型号。"""
        self._info = dict(info)
        result = assess_device(info, selected, simulated)
        self.model_value.setText(result.model if info else "连接后查询设备")
        uid = str(info.get("uid") or "--")
        self.uid_value.setText(uid)
        self.copy_button.setEnabled(uid != "--")
        self.version_value.setText(
            self._mode_version if self._mode_version != "--" else device_version(info))
        self.details_value.setText(device_details())
        self.model_value.setToolTip(result.reason or (
            "当前升级配置：STM32F103CBT6" if result.legacy else result.model))
        self.details_button.setEnabled(bool(info))
        if not info:
            self.details_button.setChecked(False)

    def _toggle_details(self, visible: bool) -> None:
        """用户展开/收起分区配置；详情不再展示硬件版本、产品ID等内部字段。"""
        self.details_value.setVisible(visible)
        self.details_button.setText("收起详情" if visible else "详细信息")

    def _copy_uid(self) -> None:
        """用户主动复制UID；只写本机剪贴板，不上传或修改设备。"""
        if self._info.get("uid"):
            QApplication.clipboard().setText(str(self._info["uid"]))

