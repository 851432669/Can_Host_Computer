"""当前账号、授权期限、退出登录和未来问题反馈入口。"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from app.gui.popovers import PopoverMessageBox as QMessageBox

from ...cloud_auth.models import CloudAuthSession
from ...cloud_auth.display import beijing_text
from ..resources import icon_path
from ..support_dialogs import FeedbackDialog, MessageCenterDialog
from ..widgets.notification_button import NotificationButton


def display_time(utc_text: str) -> str:
    """授权时间统一显示为北京时间，不显示ISO格式分隔符。"""
    try:
        return beijing_text(utc_text)
    except ValueError:
        return utc_text or "未知"


class UserPage(QWidget):
    """用户页面不接触密码和私钥，只显示当前内存会话。"""

    def __init__(self, session: CloudAuthSession, logout: Callable[[], None], cloud_service=None) -> None:
        """初始化 UserPage，保存依赖并建立默认状态。"""
        super().__init__()
        self.session = session
        self.cloud_service = cloud_service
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
        feedback = QPushButton("问题反馈")
        feedback.clicked.connect(self._open_feedback)
        self.messages = NotificationButton(
            QIcon(str(icon_path("cil-bell.png"))), self._open_messages
        )
        self.update_session(session)
        logout_button = QPushButton("退出登录")
        logout_button.setObjectName("dangerButton")
        logout_button.clicked.connect(logout)
        layout.addWidget(title)
        layout.addWidget(self.account)
        layout.addWidget(self.details)
        layout.addSpacing(10)
        layout.addWidget(feedback)
        layout.addWidget(self.messages)
        layout.addWidget(logout_button)
        outer.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
        outer.addStretch(1)

    def update_session(self, session: CloudAuthSession) -> None:
        """心跳收到云端最新授权后，原地刷新用户中心，不重新创建窗口。"""
        self.session = session
        role = "管理员" if session.role == "ADMIN" else "普通用户"
        self.account.setText(session.username)
        self.details.setText(
            f"姓名：{session.display_name or '未填写'}\n"
            f"账号类型：{role}\n"
            f"授权到期：{display_time(session.authorization_end_utc)}"
        )
        self.refresh_unread()

    def _require_online(self) -> bool:
        """校验require online相关数据或处理结果。"""
        if self.cloud_service is None or getattr(self.session, "login_mode", "") != "ONLINE":
            QMessageBox.information(self, "云端功能", "问题反馈和消息中心需要在线登录")
            return False
        return True

    def _open_feedback(self) -> None:
        """绑定或切换open feedback相关数据或处理结果。"""
        if self._require_online():
            FeedbackDialog(self.cloud_service, self.session, self).exec()

    def _open_messages(self) -> None:
        """绑定或切换open messages相关数据或处理结果。"""
        if self._require_online():
            try:
                items = self.cloud_service.tickets(self.session).get("items", [])
            except Exception as exc:
                QMessageBox.warning(self, "消息中心", str(exc))
                return
            if not items:
                QMessageBox.information(self, "消息中心", "暂时没有新消息，工单回复和系统通知会在这里出现。")
                return
            MessageCenterDialog(
                self.cloud_service, self.session, self.messages.set_unread,
                items=items, parent=self,
            ).exec()

    def refresh_unread(self) -> None:
        """显示后台心跳已经取得的未读数，主线程不执行网络请求。"""
        if self.cloud_service is None or getattr(self.session, "login_mode", "") != "ONLINE":
            self.messages.set_unread(0)
            return
        self.messages.set_unread(getattr(self.session, "unread_ticket_count", 0))
