"""固件选择、安全烧录、分包进度和运行日志页面。"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtWidgets import (
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...auth.permissions import RolePermissions
from ..widgets.device_status_card import DeviceStatusCard


class FlashPage(QWidget):
    """固件页只发出用户动作，协议执行仍由主窗口控制器串行调度。"""

    def __init__(
        self,
        choose_firmware: Callable[[], None],
        operation_requested: Callable[[str], None],
        permissions: RolePermissions,
    ) -> None:
        """初始化 FlashPage，保存依赖并建立默认状态。"""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)
        title = QLabel("固件烧录")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        # 展示同一轮询快照，不在烧录页另建连接或允许修改目标配置。
        self.device_card = DeviceStatusCard()
        self.connection_status = self.device_card.connection_status
        self.mode_status = self.device_card.mode_status
        self.auto_recovery_status = self.device_card.auto_recovery_status
        self.hardware_status = self.device_card.hardware_status
        layout.addWidget(self.device_card)

        firmware_box = QGroupBox("固件操作")
        form = QFormLayout(firmware_box)
        self.firmware = QLineEdit()
        browse = QPushButton("选择HEX")
        browse.clicked.connect(choose_firmware)
        firmware_row = QWidget()
        firmware_layout = QGridLayout(firmware_row)
        firmware_layout.setContentsMargins(0, 0, 0, 0)
        firmware_layout.addWidget(self.firmware, 0, 0)
        firmware_layout.addWidget(browse, 0, 1)
        form.addRow("固件文件", firmware_row)
        self.compatibility_status = QLabel()
        self.compatibility_status.setWordWrap(True)
        self.compatibility_status.setStyleSheet("color:#68788b;")
        form.addRow("", self.compatibility_status)

        # GUI 自动使用程序内置密钥；页面不显示密钥路径，也不提供外部选择入口。

        actions = QWidget()
        actions_layout = QGridLayout(actions)
        self.flash_button = QPushButton("烧录并运行App", actions)
        self.jump_button = QPushButton("运行App", actions)
        self.reset_button = QPushButton("App复位到Boot", actions)
        self.rollback_button = QPushButton("回滚上一版本", actions)
        for button, operation in (
            (self.flash_button, "flash"), (self.jump_button, "jump"),
            (self.reset_button, "reset"), (self.rollback_button, "rollback"),
        ):
            button.clicked.connect(
                lambda checked=False, name=operation: operation_requested(name)
            )
        actions_layout.addWidget(self.flash_button, 0, 0)
        actions_layout.addWidget(self.jump_button, 0, 1)
        actions_layout.addWidget(self.reset_button, 0, 2)
        actions_layout.addWidget(self.rollback_button, 0, 3)
        # 先归入父控件与布局，再应用原权限；无父控件的setVisible(True)会显示独立窗口。
        self.rollback_button.setVisible(permissions.can_switch_app)
        form.addRow(actions)
        layout.addWidget(firmware_box)

        self.progress = QLabel("分包进度：未开始")
        self.progress.setWordWrap(True)  # 小窗口下让校验与确认提示完整显示。
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        # 明确进度条高度及色彩，回滚的动态显示也使用同一条形区域。
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #dbe3ec; border-radius: 5px;
                background: white; min-height: 18px; text-align: center;
            }
            QProgressBar::chunk { background: #2f80ed; border-radius: 4px; }
        """)
        layout.addWidget(self.progress)
        layout.addWidget(self.progress_bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("CAN操作与固件烧录日志")
        layout.addWidget(self.log, 1)
