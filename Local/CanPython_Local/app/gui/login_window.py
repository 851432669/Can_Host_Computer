"""QQ风格的本地账号登录、注册申请和忘记密码授权界面。"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import (
    QIcon,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..auth import AuthSession, LocalAuthorizationService
from .resources import icon_path as resource_icon_path
from .gradient_mesh import animation_timing  # 兼容原有动画参数导入入口。
from .widgets.animated_background import AnimatedGradientWidget
from .login_memory import LoginMemory
from ..preferences.paths import login_preferences


class LoginWindow(QMainWindow):
    """登录保持简洁；账号注册和密码修改通过管理员签名授权完成。"""

    def __init__(
        self,
        service: LocalAuthorizationService,
        authenticated: Callable[[AuthSession], None],
        icon_path: Path,
    ) -> None:
        super().__init__()
        self.service = service
        self.authenticated = authenticated
        self.icon_path = icon_path
        self._drag_position: QPoint | None = None
        self.setWindowTitle("STM32 CAN升级工具")
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowMinimizeButtonHint |
            Qt.WindowType.WindowCloseButtonHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(410, 590)
        self._build_ui()

    def _build_ui(self) -> None:
        background = AnimatedGradientWidget(corner_radius=12.0)
        background.setObjectName("background")
        self.setCentralWidget(background)
        root = QVBoxLayout(background)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(12, 6, 6, 0)
        top.addStretch(1)
        minimize = QPushButton("—")
        minimize.setObjectName("windowButton")
        minimize.setText("")
        minimize.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarMinButton))
        minimize.clicked.connect(self.showMinimized)
        close = QPushButton("×")
        close.setObjectName("closeButton")
        close.setText("")
        close.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        close.clicked.connect(self.close)
        top.addWidget(minimize)
        top.addWidget(close)
        root.addLayout(top)

        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # 页面使用高清 PNG，窗口仍使用 ICO，避免放大 ICO 默认的小尺寸帧。
        pixmap = QPixmap(str(resource_icon_path("logo_420x420.png")))
        if not pixmap.isNull():
            # 由登录页调用资源层，按屏幕像素比缩放，保持高 DPI 下的清晰度。
            ratio = self.devicePixelRatioF()
            scaled_logo = pixmap.scaled(
                round(74 * ratio), round(74 * ratio),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled_logo.setDevicePixelRatio(ratio)
            logo.setPixmap(scaled_logo)
        logo.setFixedHeight(92)
        root.addWidget(logo)

        title = QLabel("STM32 CAN 升级工具")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._login_page())
        self.pages.addWidget(self._register_page())
        self.pages.addWidget(self._reset_page())
        self.pages.addWidget(self._extend_page())
        root.addWidget(self.pages, 1)

        self.setStyleSheet("""
            #background { border-radius: 12px; border: 1px solid #b9c9dc; }
            QLabel { color: #36445a; font-size: 14px; }
            QLabel#title { color: #253753; font-size: 21px; font-weight: 600; margin-bottom: 16px; }
            QFrame#card { background: rgba(255, 255, 255, 42); border: none; }
            QLineEdit {
                background: rgba(255, 255, 255, 225); border: 1px solid rgba(255,255,255,180);
                border-radius: 10px; padding: 0 16px; min-height: 46px;
                color: #26364f; font-size: 15px;
            }
            QLineEdit:focus { border: 1px solid #70b9f4; }
            QPushButton#primary {
                min-height: 44px; border: none; border-radius: 10px;
                background: #80c5f5; color: white; font-size: 16px;
            }
            QPushButton#primary:hover { background: #62b7f1; }
            QPushButton#primary:pressed { background: #4ca8e6; }
            QPushButton#link { border: none; background: transparent; color: #238fe5; font-size: 14px; }
            QPushButton#link:hover { color: #0874c8; text-decoration: underline; }
            QPushButton#secondary {
                min-height: 38px; border: 1px solid #87bde4; border-radius: 9px;
                background: rgba(255,255,255,150); color: #2778ad;
            }
            QPushButton#windowButton, QPushButton#closeButton {
                width: 34px; height: 28px; border: none; border-radius: 5px;
                background: transparent; color: #2e3a4c; font-size: 18px;
            }
            QPushButton#windowButton:hover { background: rgba(255,255,255,120); }
            QPushButton#closeButton:hover { background: #e95b64; color: white; }
        """)

    @staticmethod
    def _password_edit(placeholder: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setEchoMode(QLineEdit.EchoMode.Password)
        return edit

    @staticmethod
    def _text_edit(placeholder: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        return edit

    @staticmethod
    def _page_frame() -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(46, 20, 46, 26)
        layout.setSpacing(13)
        return frame, layout

    def _login_page(self) -> QWidget:
        page, layout = self._page_frame()
        self.login_username = self._text_edit("输入账号")
        self.login_password = self._password_edit("输入密码")
        self.login_password.returnPressed.connect(self.login)
        layout.addWidget(self.login_username)
        layout.addWidget(self.login_password)
        # 登录窗口只负责回填；授权服务仍按原流程验证密码及授权期限。
        store_path = getattr(getattr(self.service, "store", None), "path", None)
        data_dir = Path(store_path).parent if store_path is not None else None
        self._login_memory = LoginMemory(
            self.login_username, self.login_password, login_preferences("local", data_dir))
        self.remember_password = self._login_memory.checkbox
        options = QHBoxLayout()
        options.addStretch(1)
        options.addWidget(self.remember_password)
        layout.addLayout(options)
        layout.addSpacing(8)
        login_button = QPushButton("登录")
        login_button.setObjectName("primary")
        login_button.clicked.connect(self.login)
        layout.addWidget(login_button)
        layout.addStretch(1)
        links = QHBoxLayout()
        links.addStretch(1)
        forgot = QPushButton("忘记密码")
        forgot.setObjectName("link")
        forgot.clicked.connect(lambda: self.pages.setCurrentIndex(2))
        register = QPushButton("注册账号")
        register.setObjectName("link")
        register.clicked.connect(lambda: self.pages.setCurrentIndex(1))
        links.addWidget(forgot)
        separator = QLabel("|")
        separator.setStyleSheet("color: #8b9bb2;")
        links.addWidget(separator)
        links.addWidget(register)
        separator2 = QLabel("|")
        separator2.setStyleSheet("color: #8b9bb2;")
        links.addWidget(separator2)
        extend = QPushButton("延长授权")
        extend.setObjectName("link")
        extend.clicked.connect(lambda: self.pages.setCurrentIndex(3))
        links.addWidget(extend)
        links.addStretch(1)
        layout.addLayout(links)
        authorization_login = QHBoxLayout()
        import_login = QPushButton("导入授权文件")
        import_login.setObjectName("link")
        import_login.clicked.connect(self.import_authorization)
        authorization_login.addStretch(1)
        authorization_login.addWidget(import_login)
        authorization_login.addStretch(1)
        layout.addLayout(authorization_login)
        return page

    def _register_page(self) -> QWidget:
        page, layout = self._page_frame()
        heading = QLabel("注册账号")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.register_username = self._text_edit("账号")
        self.register_display_name = self._text_edit("姓名")
        self.register_password = self._password_edit("密码")
        self.register_confirm = self._password_edit("确认密码")
        layout.addWidget(heading)
        for widget in (
            self.register_username, self.register_display_name,
            self.register_password, self.register_confirm,
        ):
            layout.addWidget(widget)
        generate = QPushButton("生成注册申请文件")
        generate.setObjectName("primary")
        generate.clicked.connect(self.generate_register_request)
        import_auth = QPushButton("导入授权并完成注册")
        import_auth.setObjectName("secondary")
        import_auth.clicked.connect(self.import_authorization)
        back = QPushButton("返回登录")
        back.setObjectName("link")
        back.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        layout.addWidget(generate)
        layout.addWidget(import_auth)
        layout.addWidget(back)
        return page

    def _reset_page(self) -> QWidget:
        page, layout = self._page_frame()
        heading = QLabel("忘记密码")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.reset_username = self._text_edit("账号")
        self.reset_password = self._password_edit("新密码")
        self.reset_confirm = self._password_edit("确认新密码")
        layout.addWidget(heading)
        layout.addWidget(self.reset_username)
        layout.addWidget(self.reset_password)
        layout.addWidget(self.reset_confirm)
        generate = QPushButton("生成修改密码申请")
        generate.setObjectName("primary")
        generate.clicked.connect(self.generate_reset_request)
        import_auth = QPushButton("导入授权并修改密码")
        import_auth.setObjectName("secondary")
        import_auth.clicked.connect(self.import_authorization)
        back = QPushButton("返回登录")
        back.setObjectName("link")
        back.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        layout.addWidget(generate)
        layout.addWidget(import_auth)
        layout.addWidget(back)
        layout.addStretch(1)
        return page

    def _extend_page(self) -> QWidget:
        """授权未到期也允许申请延期，管理员签发后从原到期日继续累加。"""
        page, layout = self._page_frame()
        heading = QLabel("延长账号授权")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.extend_username = self._text_edit("账号")
        self.extend_status = QLabel("输入账号后生成延期申请文件")
        self.extend_status.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(self.extend_username)
        layout.addWidget(self.extend_status)
        generate = QPushButton("生成延长授权申请")
        generate.setObjectName("primary")
        generate.clicked.connect(self.generate_extend_request)
        import_auth = QPushButton("导入授权并延长期限")
        import_auth.setObjectName("secondary")
        import_auth.clicked.connect(self.import_authorization)
        back = QPushButton("返回登录")
        back.setObjectName("link")
        back.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        layout.addWidget(generate)
        layout.addWidget(import_auth)
        layout.addWidget(back)
        layout.addStretch(1)
        return page

    def _request_output(self, username: str, action: str) -> str:
        suggested = f"{username or 'account'}_{action.lower()}.canreq.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "保存授权申请文件", suggested, "授权申请 (*.canreq.json)"
        )
        return path

    def generate_register_request(self) -> None:
        if self.register_password.text() != self.register_confirm.text():
            QMessageBox.warning(self, "注册信息", "两次输入的密码不一致")
            return
        if not self.register_display_name.text().strip():
            QMessageBox.warning(self, "注册信息", "姓名不能为空")
            return
        output = self._request_output(self.register_username.text().strip(), "register")
        if not output:
            return
        try:
            self.service.create_request(
                "REGISTER", self.register_username.text(), output,
                self.register_password.text(), self.register_display_name.text(),
            )
            QMessageBox.information(
                self, "申请已生成", "请把申请文件发给管理员签发，再导入授权文件。"
            )
        except Exception as exc:
            QMessageBox.critical(self, "生成失败", str(exc))

    def generate_reset_request(self) -> None:
        if self.reset_password.text() != self.reset_confirm.text():
            QMessageBox.warning(self, "修改密码", "两次输入的新密码不一致")
            return
        output = self._request_output(self.reset_username.text().strip(), "reset")
        if not output:
            return
        try:
            self.service.create_request(
                "RESET_PASSWORD", self.reset_username.text(), output,
                self.reset_password.text(),
            )
            QMessageBox.information(
                self, "申请已生成", "请把申请文件发给管理员签发，再导入授权文件。"
            )
        except Exception as exc:
            QMessageBox.critical(self, "生成失败", str(exc))

    def generate_extend_request(self) -> None:
        username = self.extend_username.text().strip()
        output = self._request_output(username, "extend")
        if not output:
            return
        try:
            summary = self.service.authorization_summary(username)
            self.service.create_request("EXTEND_LICENSE", username, output)
            self.extend_status.setText(
                f"当前授权到期：{summary['authorization_end_utc']}\n"
                "管理员签发时选择延长天数；未到期会从原到期日继续累加。"
            )
            QMessageBox.information(
                self, "申请已生成", "请把延期申请发给管理员签发，再导入授权文件。"
            )
        except Exception as exc:
            QMessageBox.critical(self, "生成失败", str(exc))

    def generate_login_request(self) -> None:
        username = self.login_username.text().strip()
        output = self._request_output(username, "login")
        if not output:
            return
        try:
            self.service.create_request("LOGIN", username, output)
            QMessageBox.information(
                self, "申请已生成", "管理员签发后导入，可执行一次免密码授权登录。"
            )
        except Exception as exc:
            QMessageBox.critical(self, "生成失败", str(exc))

    def import_authorization(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入管理员授权文件", "", "授权文件 (*.canauth.json);;JSON (*.json)"
        )
        if not path:
            return
        try:
            action, session = self.service.import_authorization(path)
            if action == "RESET_PASSWORD":
                self._login_memory.forget_password()
                QMessageBox.information(self, "修改成功", "密码已经修改，请使用新密码登录。")
                self.pages.setCurrentIndex(0)
                return
            if action == "EXTEND_LICENSE":
                QMessageBox.information(self, "延期成功", "账号授权期限已经延长。")
                self.pages.setCurrentIndex(0)
                return
            if session is None:
                raise ValueError("授权完成但没有生成登录会话")
            QMessageBox.information(
                self, "授权成功",
                "注册并登录成功。" if action == "REGISTER" else "授权登录成功。",
            )
            # 授权文件登录不等于输入密码已验证，只记账号，不保存输入框中的其他密码。
            self._login_memory.authenticated(session.username)
            self.authenticated(session)
        except Exception as exc:
            QMessageBox.critical(self, "授权失败", str(exc))

    def login(self) -> None:
        try:
            session = self.service.login(
                self.login_username.text(), self.login_password.text()
            )
            self._login_memory.authenticated(session.username, self.login_password.text())
            self.authenticated(session)
        except Exception as exc:
            QMessageBox.warning(self, "登录失败", str(exc))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 55:
            self._drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_position is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_position = None
        event.accept()
