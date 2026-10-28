"""当前账号、授权期限、退出登录和未来问题反馈入口。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from app.gui.popovers import PopoverMessageBox as QMessageBox

from ...auth import AuthSession


def display_time(utc_text: str) -> str:
    try:
        value = datetime.fromisoformat(utc_text.replace("Z", "+00:00"))
        return value.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return utc_text or "未知"


class UserPage(QWidget):
    """用户页面不接触密码和私钥，只显示当前内存会话。"""

    def __init__(self, session: AuthSession, logout: Callable[[], None]) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(80, 70, 80, 70)
        outer.addStretch(1)
        card = QFrame()
        card.setObjectName("userCard")
        card.setMaximumWidth(560)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(52, 42, 52, 42)
        layout.setSpacing(18)
        title = QLabel("当前用户")
        title.setObjectName("pageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        account = QLabel(session.username)
        account.setAlignment(Qt.AlignmentFlag.AlignCenter)
        account.setStyleSheet("font-size: 23px; font-weight: 600;")
        role = "管理员" if session.role == "ADMIN" else "普通用户"
        details = QLabel(
            f"姓名：{session.display_name or '未填写'}\n"
            f"账号类型：{role}\n"
            f"授权到期：{display_time(session.authorization_end_utc)}"
        )
        details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        feedback = QPushButton("问题反馈")
        feedback.clicked.connect(
            lambda: QMessageBox.information(
                self, "问题反馈", "当前离线版本暂未开放此功能，后续接入服务器后可扩展。"
            )
        )
        logout_button = QPushButton("退出登录")
        logout_button.setObjectName("dangerButton")
        logout_button.clicked.connect(logout)
        layout.addWidget(title)
        layout.addWidget(account)
        layout.addWidget(details)
        layout.addSpacing(10)
        layout.addWidget(feedback)
        layout.addWidget(logout_button)
        outer.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
        outer.addStretch(1)
