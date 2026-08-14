"""当前账号、授权期限、退出登录和未来问题反馈入口。"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...auth import AuthSession
from ...cloud_auth.display import beijing_text


def display_time(utc_text: str) -> str:
    """授权时间统一显示为北京时间，不显示ISO格式分隔符。"""
    try:
        return beijing_text(utc_text)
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
        self.account = QLabel(session.username)
        self.account.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.account.setStyleSheet("font-size: 23px; font-weight: 600;")
        self.details = QLabel()
        self.details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.update_session(session)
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
        layout.addWidget(self.account)
        layout.addWidget(self.details)
        layout.addSpacing(10)
        layout.addWidget(feedback)
        layout.addWidget(logout_button)
        outer.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
        outer.addStretch(1)

    def update_session(self, session: AuthSession) -> None:
        """心跳收到云端最新授权后，原地刷新用户中心，不重新创建窗口。"""
        role = "管理员" if session.role == "ADMIN" else "普通用户"
        self.account.setText(session.username)
        self.details.setText(
            f"姓名：{session.display_name or '未填写'}\n"
            f"账号类型：{role}\n"
            f"授权到期：{display_time(session.authorization_end_utc)}"
        )
