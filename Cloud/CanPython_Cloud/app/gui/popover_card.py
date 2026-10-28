"""统一气泡卡片：无系统标题栏，消息与确认共用布局，文本按纯文本显示。"""
from pathlib import Path
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (QApplication, QDialog, QFrame, QGraphicsDropShadowEffect,
    QHBoxLayout, QLabel, QPushButton, QVBoxLayout)


class PopoverCard(QDialog):
    """调用方指定按钮回调；点击外部、关闭或Esc都不能成为肯定确认。"""
    def __init__(self, parent, title, message, *, level="info", file_path=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(title)
        self._owner = parent.window() if parent is not None else None
        # 日历等小型Popup不是居中基准，沿父级找到所属业务窗口。
        while (self._owner is not None and self._owner.windowType() == Qt.WindowType.Popup
               and self._owner.parentWidget() is not None):
            self._owner = self._owner.parentWidget().window()
        self.file_path = Path(file_path) if file_path is not None else None
        owner_width = self._owner.width() if self._owner is not None else 440
        self.setFixedWidth(min(360, max(260, round(owner_width * 0.76))))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 12, 10, 12)
        self.card = QFrame()
        self.card.setObjectName("noticeCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(30, 50, 80, 45))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        header = QHBoxLayout()
        colors = {"info": "#2875d2", "warning": "#b7770a", "error": "#d34b4b", "question": "#2875d2"}
        color = colors.get(level, colors["info"])
        icon = QLabel("?" if level == "question" else "!" if level in ("warning", "error") else "i")
        icon.setFixedSize(22, 22)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background:{color};color:white;border-radius:11px;font-weight:700;")
        self.heading = QLabel(str(title))
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setWordWrap(True)
        self.heading.setStyleSheet("font-size:13px;font-weight:600;color:#20324b;")
        close = QPushButton("×")
        close.setObjectName("noticeClose")
        close.setFixedSize(24, 24)
        close.clicked.connect(self.reject)
        header.addWidget(icon)
        header.addWidget(self.heading, 1)
        header.addWidget(close)
        layout.addLayout(header)
        self.message = QLabel(str(message))
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.message)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch(1)
        if self.file_path is not None:
            self.add_button("复制路径", lambda: QApplication.clipboard().setText(str(self.file_path)))
            self.add_button("打开文件夹", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.file_path.parent))))
        layout.addLayout(self.buttons)
        self.setStyleSheet("""
            QFrame#noticeCard { background:white; border:1px solid #dce4ef; border-radius:12px; }
            QLabel { color:#4b5c73; background:transparent; border:0; font-size:12px; }
            QPushButton { background:#f4f7fb; color:#395775; border:1px solid #dae3ee;
                border-radius:7px; min-height:24px; padding:2px 8px; font-size:12px; }
            QPushButton:hover { background:#e8f1fc; }
            QPushButton#noticePrimary { background:#2879da; color:white; border:1px solid #2879da; }
            QPushButton#noticeClose { background:transparent; border:0; padding:0; min-height:20px; font-size:20px; }
        """)

    def add_button(self, text, callback, *, primary=False, default=False):
        """确认卡片将默认焦点交给取消按钮，提示卡片交给关闭按钮。"""
        button = QPushButton(text)
        if primary:
            button.setObjectName("noticePrimary")
        button.setDefault(default)
        button.setAutoDefault(default)
        button.clicked.connect(callback)
        self.buttons.addWidget(button)
        return button

    def showEvent(self, event):
        """所有提示和确认在所属窗口居中；焦点、触发按钮和导入文件位置不影响定位。"""
        super().showEvent(event)
        self.adjustSize()
        owner = self._owner
        screen = (owner.screen() if owner is not None else QApplication.primaryScreen()).availableGeometry()
        center = owner.frameGeometry().center() if owner is not None else screen.center()
        x, y = center.x() - self.width() // 2, center.y() - self.height() // 2
        self.move(max(screen.left() + 8, min(x, screen.right() - self.width() - 8)),
                  max(screen.top() + 8, min(y, screen.bottom() - self.height() - 8)))
