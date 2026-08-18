"""用户中心使用的柔和风格对话框基础组件。"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


SOFT_DIALOG_STYLE = """
QDialog#softDialog { background: #f5f8ff; }
QFrame#softCard {
    background: #ffffff;
    border: 1px solid #e1e8f5;
    border-radius: 18px;
}
QLabel#softTitle { color: #263b5e; font-size: 20px; font-weight: 700; }
QLabel#softSubtitle { color: #7b8ba5; font-size: 13px; }
QLabel#fieldLabel { color: #405471; font-weight: 600; }
QLabel#softCounter { color: #8b98ad; font-size: 12px; }
QLineEdit, QComboBox, QTextEdit, QTextBrowser, QListWidget {
    background: #fbfcff;
    color: #263b5e;
    border: 1px solid #dbe4f2;
    border-radius: 10px;
    padding: 8px 10px;
    selection-background-color: #8eabef;
}
QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QListWidget:focus {
    border: 1px solid #779cf0;
    background: #ffffff;
}
QComboBox { min-height: 24px; }
QComboBox::drop-down { border: none; width: 30px; }
QListWidget { padding: 7px; }
QListWidget::item { border-radius: 9px; padding: 11px 10px; margin: 2px; }
QListWidget::item:hover { background: #f0f4ff; }
QListWidget::item:selected { background: #e7edff; color: #315aa8; }
QPushButton {
    min-height: 34px;
    padding: 2px 18px;
    color: #52647d;
    background: #ffffff;
    border: 1px solid #ccd9ed;
    border-radius: 9px;
}
QPushButton:hover { background: #f2f6ff; border-color: #9bb4e8; }
QPushButton#softPrimary {
    color: white;
    font-weight: 600;
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #7198ee, stop:1 #8a7eea);
}
QPushButton#softPrimary:hover { background: #6f89e8; }
QLabel#emptyIcon {
    color: #6f8fe3;
    background: #eaf0ff;
    border: 1px solid #d9e4ff;
    border-radius: 28px;
    font-size: 25px;
    font-weight: 700;
}
"""


class SoftDialog(QDialog):
    """为用户中心弹窗提供一致的背景、留白和白色圆角卡片。"""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("softDialog")
        self.setWindowTitle(title)
        self.setStyleSheet(SOFT_DIALOG_STYLE)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        self.card = QFrame()
        self.card.setObjectName("softCard")
        self.content = QVBoxLayout(self.card)
        self.content.setContentsMargins(28, 25, 28, 25)
        self.content.setSpacing(14)
        outer.addWidget(self.card)

    def add_heading(self, title: str, subtitle: str = "") -> None:
        """向卡片顶部加入统一的标题和可选说明。"""
        heading = QLabel(title)
        heading.setObjectName("softTitle")
        self.content.addWidget(heading)
        if subtitle:
            note = QLabel(subtitle)
            note.setObjectName("softSubtitle")
            note.setWordWrap(True)
            self.content.addWidget(note)


class EmptyMessageDialog(SoftDialog):
    """替代系统消息框，以柔和的空状态展示“暂无消息”。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("消息中心", parent)
        self.setFixedSize(390, 280)

        self.content.addStretch(1)
        icon = QLabel("✓")
        icon.setObjectName("emptyIcon")
        icon.setFixedSize(58, 58)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.content.addWidget(icon, alignment=Qt.AlignmentFlag.AlignCenter)

        title = QLabel("暂时没有新消息")
        title.setObjectName("softTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.content.addWidget(title)

        subtitle = QLabel("工单回复和系统通知会在这里出现")
        subtitle.setObjectName("softSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.content.addWidget(subtitle)

        confirm = QPushButton("我知道了")
        confirm.setObjectName("softPrimary")
        confirm.setFixedWidth(132)
        confirm.clicked.connect(self.accept)
        self.content.addSpacing(4)
        self.content.addWidget(confirm, alignment=Qt.AlignmentFlag.AlignCenter)
        self.content.addStretch(1)
