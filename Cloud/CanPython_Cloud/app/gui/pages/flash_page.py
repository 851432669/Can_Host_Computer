"""固件选择、安全烧录、分包进度和运行日志页面。"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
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

from ...domain.protocol import DEFAULT_KEY_PATH
from ...auth.permissions import RolePermissions


class FlashPage(QWidget):
    """固件页只发出用户动作，协议执行仍由主窗口控制器串行调度。"""

    def __init__(
        self,
        choose_firmware: Callable[[], None],
        choose_key: Callable[[], None],
        operation_requested: Callable[[str], None],
        permissions: RolePermissions,
    ) -> None:
        """初始化 FlashPage，保存依赖并建立默认状态。"""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        title = QLabel("固件烧录")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        status = QGroupBox("CAN与STM32状态")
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

        firmware_box = QGroupBox("固件操作")
        form = QFormLayout(firmware_box)
        self.firmware = QLineEdit()
        browse = QPushButton("选择BIN/HEX")
        browse.clicked.connect(choose_firmware)
        firmware_row = QWidget()
        firmware_layout = QGridLayout(firmware_row)
        firmware_layout.setContentsMargins(0, 0, 0, 0)
        firmware_layout.addWidget(self.firmware, 0, 0)
        firmware_layout.addWidget(browse, 0, 1)
        form.addRow("固件文件", firmware_row)

        self.key = QLineEdit(str(DEFAULT_KEY_PATH))
        key_browse = QPushButton("选择密钥")
        key_browse.clicked.connect(choose_key)
        key_row = QWidget()
        key_layout = QGridLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.addWidget(self.key, 0, 0)
        key_layout.addWidget(key_browse, 0, 1)
        form.addRow("AES/HMAC密钥", key_row)

        actions = QWidget()
        actions_layout = QGridLayout(actions)
        self.flash_button = QPushButton("烧录并运行App")
        self.jump_button = QPushButton("运行App")
        self.reset_button = QPushButton("App复位到Boot")
        self.rollback_button = QPushButton("回滚上一版本")
        # 回滚会交换Primary/Secondary，普通用户界面不展示此高风险入口。
        self.rollback_button.setVisible(permissions.can_switch_app)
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
        form.addRow(actions)
        layout.addWidget(firmware_box)

        self.progress = QLabel("分包进度：未开始")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress)
        layout.addWidget(self.progress_bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("CAN操作与固件烧录日志")
        layout.addWidget(self.log, 1)
