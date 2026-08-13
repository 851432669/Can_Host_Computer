"""QQ风格的本地账号登录、注册申请和忘记密码授权界面。"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QElapsedTimer, QEvent, QPoint, QTimer, Qt
from PyQt6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QImage,
    QPainter,
    QPixmap,
    QRadialGradient,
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


def animation_timing(refresh_rate: float) -> tuple[int, int]:
    """把屏幕刷新率转换为 60–144 FPS 范围内的定时参数。"""
    if not math.isfinite(refresh_rate) or refresh_rate <= 0:
        refresh_rate = 60.0
    target_fps = min(144, max(60, round(refresh_rate)))
    return target_fps, max(1, round(1000 / target_fps))


def light_layer_centers(
    width: int, height: int, elapsed_seconds: float,
) -> tuple[tuple[float, float], ...]:
    """计算粉色光晕/核心、淡紫和冰蓝图层的连续运动中心。"""
    pink_center = (
        width * (0.50 + 0.40 * math.sin(elapsed_seconds * 0.62)),
        height * (
            0.50 + 0.36 * math.cos(elapsed_seconds * 0.50 + 0.35)
        ),
    )
    return (
        pink_center,
        pink_center,
        (
            width * (
                0.50 + 0.45 * math.cos(elapsed_seconds * 0.48 + 1.40)
            ),
            height * (
                0.50 + 0.35 * math.sin(elapsed_seconds * 0.56 + 2.00)
            ),
        ),
        (
            width * (
                0.50 + 0.42 * math.sin(elapsed_seconds * 0.52 + 2.60)
            ),
            height * (
                0.50 + 0.40 * math.cos(elapsed_seconds * 0.44 + 0.80)
            ),
        ),
    )


class AnimatedGradientWidget(QWidget):
    """使用预渲染柔光图层绘制微粉动态背景。"""

    def __init__(self) -> None:
        super().__init__()
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._light_layers: list[QImage] = []
        self._layer_signature: tuple[int, int, float] | None = None
        self._application_active = (
            QGuiApplication.applicationState()
            == Qt.ApplicationState.ApplicationActive
        )
        self._screen_signal_connected = False
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._advance)
        application = QGuiApplication.instance()
        if application is not None:
            application.applicationStateChanged.connect(
                self._on_application_state_changed
            )

    def _advance(self) -> None:
        self.update()

    @staticmethod
    def _soft_light_image(
        diameter: int, device_pixel_ratio: float, color: QColor,
    ) -> QImage:
        pixel_diameter = max(1, round(diameter * device_pixel_ratio))
        image = QImage(
            pixel_diameter,
            pixel_diameter,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.fill(Qt.GlobalColor.transparent)
        image.setDevicePixelRatio(device_pixel_ratio)

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = diameter / 2.0
        gradient = QRadialGradient(radius, radius, radius)
        gradient.setColorAt(0.0, color)
        middle = QColor(color)
        middle.setAlpha(round(color.alpha() * 0.58))
        gradient.setColorAt(0.48, middle)
        edge = QColor(color)
        edge.setAlpha(0)
        gradient.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(0, 0, diameter, diameter)
        painter.end()
        return image

    def _ensure_light_layers(self) -> None:
        if self.width() <= 0 or self.height() <= 0:
            return
        device_pixel_ratio = max(1.0, float(self.devicePixelRatioF()))
        signature = (self.width(), self.height(), device_pixel_ratio)
        if signature == self._layer_signature:
            return
        base_size = max(self.width(), self.height())
        layer_specs = (
            (1.65, QColor(255, 226, 243, 105)),
            (0.95, QColor(255, 207, 234, 180)),
            (1.35, QColor(235, 224, 255, 55)),
            (1.35, QColor(195, 235, 255, 30)),
        )
        self._light_layers = [
            self._soft_light_image(
                math.ceil(base_size * diameter_ratio),
                device_pixel_ratio,
                color,
            )
            for diameter_ratio, color in layer_specs
        ]
        self._layer_signature = signature

    def _configure_timer_for_screen(self, screen=None) -> None:
        screen = screen or self.screen()
        refresh_rate = screen.refreshRate() if screen is not None else 60.0
        _, interval_ms = animation_timing(refresh_rate)
        self.timer.setInterval(interval_ms)

    def _sync_animation_state(self) -> None:
        should_run = (
            self.isVisible()
            and not self.window().isMinimized()
            and self._application_active
        )
        if should_run and not self.timer.isActive():
            self.timer.start()
        elif not should_run and self.timer.isActive():
            self.timer.stop()

    def _on_application_state_changed(self, state) -> None:
        self._application_active = (
            state == Qt.ApplicationState.ApplicationActive
        )
        self._sync_animation_state()

    def _on_screen_changed(self, screen) -> None:
        self._configure_timer_for_screen(screen)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._ensure_light_layers()
        self._configure_timer_for_screen()
        window_handle = self.window().windowHandle()
        if window_handle is not None and not self._screen_signal_connected:
            window_handle.screenChanged.connect(self._on_screen_changed)
            self._screen_signal_connected = True
        self._sync_animation_state()

    def hideEvent(self, event) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_animation_state()

    def resizeEvent(self, event) -> None:
        self._ensure_light_layers()
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:
        del event
        self._ensure_light_layers()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(218, 241, 255))

        elapsed_seconds = self._elapsed.elapsed() / 1000.0
        centers = light_layer_centers(
            self.width(), self.height(), elapsed_seconds,
        )
        for layer, (center_x, center_y) in zip(self._light_layers, centers):
            logical_width = layer.width() / layer.devicePixelRatio()
            logical_height = layer.height() / layer.devicePixelRatio()
            painter.drawImage(
                round(center_x - logical_width / 2.0),
                round(center_y - logical_height / 2.0),
                layer,
            )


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
        background = AnimatedGradientWidget()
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
        pixmap = QPixmap(str(self.icon_path))
        if not pixmap.isNull():
            logo.setPixmap(
                pixmap.scaled(74, 74, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
            )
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
        create_login_request = QPushButton("生成授权登录申请")
        create_login_request.setObjectName("link")
        create_login_request.clicked.connect(self.generate_login_request)
        import_login = QPushButton("导入授权文件")
        import_login.setObjectName("link")
        import_login.clicked.connect(self.import_authorization)
        authorization_login.addStretch(1)
        authorization_login.addWidget(create_login_request)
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
            self.authenticated(session)
        except Exception as exc:
            QMessageBox.critical(self, "授权失败", str(exc))

    def login(self) -> None:
        try:
            session = self.service.login(
                self.login_username.text(), self.login_password.text()
            )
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
