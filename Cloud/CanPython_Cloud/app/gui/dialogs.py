"""云端登录流程使用的轻量自定义提示框。"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class NoticeDialog(QDialog):
    """使用与主界面一致的按钮和配色，替代平台原生消息框。"""

    def __init__(
        self, parent: QWidget | None, title: str, message: str,
        *, level: str = "info", file_path: Path | None = None,
    ) -> None:
        """初始化 NoticeDialog，保存依赖并建立默认状态。"""
        super().__init__(parent)
        self.file_path = file_path
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(390)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(18)
        message_label = QLabel(message)
        message_label.setObjectName(f"notice_{level}")
        message_label.setWordWrap(True)
        message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(message_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        if file_path is not None:
            copy_button = QPushButton("复制路径")
            copy_button.clicked.connect(self._copy_path)
            open_button = QPushButton("打开文件夹")
            open_button.clicked.connect(self._open_folder)
            buttons.addWidget(copy_button)
            buttons.addWidget(open_button)
        confirm = QPushButton("确定")
        confirm.setObjectName("primary")
        confirm.clicked.connect(self.accept)
        confirm.setDefault(True)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

        self.setStyleSheet("""
            QDialog { background: #f5f9fe; }
            QLabel { color: #31455f; font-size: 14px; line-height: 1.5; }
            QLabel#notice_warning, QLabel#notice_error { color: #8c3c34; }
            QPushButton { min-width: 84px; min-height: 34px; padding: 0 12px;
                          color: #246da8; background: white;
                          border: 1px solid #a9cae8; border-radius: 7px; }
            QPushButton:hover { background: #e8f3fd; }
            QPushButton#primary { color: white; background: #2584df; border: none; }
            QPushButton#primary:hover { background: #1474cc; }
        """)

    def _copy_path(self) -> None:
        """执行copy path内部辅助逻辑。"""
        if self.file_path is not None:
            QApplication.clipboard().setText(str(self.file_path))

    def _open_folder(self) -> None:
        """绑定或切换open folder相关数据或处理结果。"""
        if self.file_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.file_path.parent)))


def show_notice(
    parent: QWidget | None, title: str, message: str,
    *, level: str = "info", file_path: Path | None = None,
) -> None:
    """绑定或切换show notice相关数据或处理结果。"""
    NoticeDialog(parent, title, message, level=level, file_path=file_path).exec()
