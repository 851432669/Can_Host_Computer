"""服务器版登录窗口：在线/离线登录、注册、找回密码和许可证管理。"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QPoint, QThread, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QStackedWidget, QStyle, QVBoxLayout, QWidget,
)

from ..cloud_auth.display import beijing_text
from ..cloud_auth.models import CloudAuthSession
from ..cloud_auth.paths import runtime_root
from ..cloud_auth.server_config import server_environment_text
from ..cloud_auth.service import CloudAuthenticationService, RegistrationRejectedError
from ..cloud_auth.status_text import review_status_text
from ..cloud_auth.remembered_account import RememberedAccountStore
from .dialogs import show_notice
from .animated_background import AnimatedGradientWidget
from .auth_worker import OnlineLoginWorker
from .resources import icon_path as resource_icon_path
from .login_memory import LoginMemory
from ..preferences.paths import login_preferences


class CloudLoginWindow(QMainWindow):
    """仅负责输入与呈现，认证、验签和文件存储均由服务层完成。"""

    def __init__(
        self,
        service: CloudAuthenticationService,
        authenticated: Callable[[CloudAuthSession], None],
        icon_path: Path,
    ) -> None:
        """初始化 CloudLoginWindow，保存依赖并建立默认状态。"""
        super().__init__()
        self.service = service
        self.authenticated = authenticated
        self._drag_position: QPoint | None = None
        self._server_environment = server_environment_text(service.api.server_url)
        self._login_thread: QThread | None = None
        self._login_worker: OnlineLoginWorker | None = None
        self._submitted_login: tuple[str, str] | None = None
        self.setWindowTitle(f"STM32 CAN升级工具 - {self._server_environment}")
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(410, 590)
        self.pages = QStackedWidget()
        self.setCentralWidget(self._shell(icon_path))
        # 新偏好按服务器隔离密码；原账号文件只作无密码迁移来源。
        data_dir = service.licenses.store.data_dir
        previous = RememberedAccountStore(data_dir / "remembered_account.json").load()
        self._login_memory = LoginMemory(
            self.username, self.password,
            login_preferences("cloud", data_dir, service.api.server_url), previous)
        self.remember_password = self._login_memory.checkbox
        self.memory_options.addStretch(1)
        self.memory_options.addWidget(self.remember_password)
        self._style()

    def _shell(self, icon_path: Path) -> QWidget:
        """执行shell内部辅助逻辑。"""
        root = AnimatedGradientWidget(corner_radius=12.0)
        root.setObjectName("background")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)

        # 无边框窗口使用自绘的最小化和关闭按钮。
        title_buttons = QHBoxLayout()
        title_buttons.setContentsMargins(12, 6, 6, 0)
        title_buttons.addStretch(1)
        minimize = QPushButton()
        minimize.setObjectName("windowButton")
        minimize.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarMinButton))
        minimize.clicked.connect(self.showMinimized)
        close = QPushButton()
        close.setObjectName("closeButton")
        close.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        close.clicked.connect(self.close)
        title_buttons.addWidget(minimize)
        title_buttons.addWidget(close)
        layout.addLayout(title_buttons)

        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # 窗口图标使用多尺寸ICO；登录页中央展示必须使用高清PNG，避免放大ICO发糊。
        pixmap = QPixmap(str(resource_icon_path("logo_420x420.png")))
        if not pixmap.isNull():
            logo.setPixmap(pixmap.scaled(
                74, 74, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        logo.setFixedHeight(92)
        title = QLabel("STM32 CAN 云端升级工具")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(logo)
        layout.addWidget(title)
        page_host = QFrame()
        page_host.setObjectName("card")
        page_layout = QVBoxLayout(page_host)
        page_layout.setContentsMargins(38, 8, 38, 24)
        page_layout.setSpacing(0)
        self.pages.addWidget(self._login_page())
        self.pages.addWidget(self._register_page())
        self.pages.addWidget(self._password_reset_page())
        page_layout.addWidget(self.pages)
        layout.addWidget(page_host, 1)
        return root

    @staticmethod
    def _edit(placeholder: str, password: bool = False) -> QLineEdit:
        """执行edit内部辅助逻辑。"""
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        if password:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        return edit

    @staticmethod
    def _heading(text: str) -> QLabel:
        """执行heading内部辅助逻辑。"""
        label = QLabel(text)
        label.setObjectName("heading")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return label

    def _login_page(self) -> QWidget:
        """执行login page内部辅助逻辑。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 4, 8, 0)
        layout.setSpacing(10)
        self.username = self._edit("账号")
        self.password = self._edit("密码", True)
        self.password.returnPressed.connect(self.online_login)

        self.online_button = QPushButton("在线登录")
        self.online_button.setObjectName("primary")
        self.online_button.clicked.connect(self.online_login)
        offline = QPushButton("离线登录")
        offline.setObjectName("secondary")
        offline.clicked.connect(self.offline_login)

        login_buttons = QHBoxLayout()
        login_buttons.setSpacing(10)
        login_buttons.addWidget(self.online_button, 2)
        login_buttons.addWidget(offline, 1)

        connection_hint = (
            "当前连接：本地测试服务器\n"
            if self._server_environment == "本地测试服务器" else ""
        )
        self.registration_status = QLabel(
            connection_hint
            + "在线登录由服务器校验；离线登录需校验账号、密码和本机许可证。"
        )
        self.registration_status.setObjectName("statusText")
        self.registration_status.setWordWrap(True)

        register = self._action_button("注册账号", lambda: self.pages.setCurrentIndex(1))
        forgot = self._action_button("忘记密码", lambda: self.pages.setCurrentIndex(2))
        claim = self._action_button("下载许可证", self.check_and_claim)
        import_license = self._action_button("导入许可证", self.import_license)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        for button in (register, forgot, claim, import_license):
            actions.addWidget(button)

        layout.addWidget(self.username)
        layout.addWidget(self.password)
        self.memory_options = QHBoxLayout()
        layout.addLayout(self.memory_options)
        layout.addLayout(login_buttons)
        layout.addWidget(self.registration_status)
        layout.addLayout(actions)
        layout.addStretch(1)
        return page

    def _action_button(self, title: str, callback) -> QPushButton:
        """执行action button内部辅助逻辑。"""
        button = QPushButton(title)
        button.setObjectName("action")
        button.clicked.connect(callback)
        return button

    def _register_page(self) -> QWidget:
        """创建或保存register page相关数据或处理结果。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(10)
        layout.addWidget(self._heading("在线注册账号"))
        form = QFormLayout()
        form.setSpacing(9)
        self.register_username = self._edit("账号")
        self.register_name = self._edit("姓名")
        self.register_password = self._edit("密码", True)
        self.register_confirm = self._edit("再次输入密码", True)
        form.addRow("账号", self.register_username)
        form.addRow("姓名", self.register_name)
        form.addRow("密码", self.register_password)
        form.addRow("确认", self.register_confirm)
        layout.addLayout(form)
        submit = QPushButton("提交服务器审核")
        submit.setObjectName("primary")
        submit.clicked.connect(self.register)
        layout.addWidget(submit)
        layout.addWidget(self._action_button("返回登录", lambda: self.pages.setCurrentIndex(0)))
        layout.addStretch(1)
        return page

    def _password_reset_page(self) -> QWidget:
        """执行password reset page内部辅助逻辑。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(8)
        layout.addWidget(self._heading("忘记密码"))

        self.reset_username = self._edit("账号")
        apply_button = QPushButton("提交网页审核")
        apply_button.setObjectName("primary")
        apply_button.clicked.connect(self.apply_password_reset)
        request_row = QHBoxLayout()
        request_row.addWidget(self.reset_username, 2)
        request_row.addWidget(apply_button, 1)
        layout.addLayout(request_row)

        self.reset_status = QLabel("提交申请后由网页管理员审核。")
        self.reset_status.setObjectName("statusText")
        self.reset_status.setWordWrap(True)
        layout.addWidget(self.reset_status)
        query = QPushButton("查询审核状态")
        query.setObjectName("secondary")
        query.clicked.connect(self.query_password_reset)
        layout.addWidget(query)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setObjectName("separator")
        layout.addWidget(separator)
        self.reset_password = self._edit("新密码", True)
        self.reset_confirm = self._edit("确认新密码", True)
        layout.addWidget(self.reset_password)
        layout.addWidget(self.reset_confirm)
        complete = QPushButton("确认修改密码")
        complete.setObjectName("primary")
        complete.clicked.connect(self.complete_password_reset)
        layout.addWidget(complete)
        layout.addWidget(self._action_button("返回登录", lambda: self.pages.setCurrentIndex(0)))
        layout.addStretch(1)
        return page

    def _credentials(self) -> tuple[str, str]:
        """执行credentials内部辅助逻辑。"""
        username = self.username.text().strip()
        password = self.password.text()
        if not username or not password:
            raise ValueError("请检查账号和密码是否输入正确")
        return username, password

    def apply_password_reset(self) -> None:
        """提交密码重置申请并等待管理员审核。"""
        try:
            username = self.reset_username.text().strip()
            if not username:
                raise ValueError("请输入需要找回密码的账号")
            self.service.apply_password_reset(username)
            self.reset_status.setText("申请已提交，等待管理员审核。")
            show_notice(self, "等待审核", "密码重置申请已提交，请等待网页管理员审核。")
        except Exception as exc:
            show_notice(self, "忘记密码", str(exc), level="warning")

    def query_password_reset(self) -> None:
        """查询并返回query password reset相关数据或处理结果。"""
        try:
            result = self.service.password_reset_status()
            message = f"当前审核状态：{review_status_text(result['status'])}"
            if result.get("rejection_reason"):
                message += f"\n原因：{result['rejection_reason']}"
            self.reset_status.setText(message)
        except Exception as exc:
            show_notice(self, "查询审核", str(exc), level="warning")

    def complete_password_reset(self) -> None:
        """审核通过后提交并保存新密码。"""
        if not self.reset_password.text():
            show_notice(self, "修改密码", "请输入新密码", level="warning")
            return
        if self.reset_password.text() != self.reset_confirm.text():
            show_notice(self, "修改密码", "两次输入的新密码不一致", level="warning")
            return
        try:
            result = self.service.complete_password_reset(self.reset_password.text())
            self._login_memory.forget_password()
            self.pages.setCurrentIndex(0)
            installed = (
                Path(result["installed_path"])
                if result.get("installed_path") else None
            )
            message = "密码已更新，请使用新密码登录。"
            if installed is not None:
                message += f"\n新许可证已保存至：\n{installed}"
            show_notice(
                self, "修改成功", message,
                file_path=installed if installed and installed.exists() else None,
            )
        except Exception as exc:
            show_notice(self, "修改密码", str(exc), level="warning")

    def register(self) -> None:
        """向服务器提交账号注册申请。"""
        if self.register_password.text() != self.register_confirm.text():
            show_notice(self, "注册信息", "两次输入的密码不一致", level="warning")
            return
        try:
            self.service.apply_registration(
                self.register_username.text(), self.register_name.text(),
                self.register_password.text(),
            )
            self.pages.setCurrentIndex(0)
            self.registration_status.setText("申请已提交，等待管理员审核。")
            show_notice(
                self, "等待审核",
                "注册信息已发送服务器。管理员批准后，请在登录前点击“下载许可证”。",
            )
        except Exception as exc:
            show_notice(self, "注册失败", str(exc), level="error")

    def check_and_claim(self) -> None:
        """校验check and claim相关数据或处理结果。"""
        try:
            result = self.service.check_and_claim()
            if result.get("installed"):
                end = beijing_text(str(result.get("expires_at") or ""))
                installed = Path(result["installed_path"])
                self.registration_status.setText(f"许可证已安装，授权截止：{end}")
                show_notice(
                    self, "授权成功",
                    f"许可证已保存至：\n{installed}\n授权截止：{end}",
                    file_path=installed,
                )
            else:
                self.registration_status.setText(
                    f"当前审核状态：{review_status_text(result['status'])}"
                )
        except RegistrationRejectedError as exc:
            self.registration_status.setText("注册失败，请重新注册")
            show_notice(self, "注册申请未通过", str(exc), level="warning")
        except Exception as exc:
            show_notice(self, "许可证领取", str(exc), level="warning")

    def online_login(self) -> None:
        """在线认证放入后台线程，服务器不可达时窗口仍可拖动和重绘。"""
        if self._login_thread is not None:
            return
        try:
            username, password = self._credentials()
        except Exception as exc:
            show_notice(self, "在线登录失败", str(exc), level="warning")
            return

        self.online_button.setEnabled(False)
        # 保存本次真实提交值；后台返回时即使输入框已改动，也不能记成其他账号密码。
        self._submitted_login = (username, password)
        self.online_button.setText("正在连接…")
        self._login_thread = QThread(self)
        self._login_worker = OnlineLoginWorker(
            self.service, username, password
        )
        self._login_worker.moveToThread(self._login_thread)
        self._login_thread.started.connect(self._login_worker.run)
        self._login_worker.succeeded.connect(self._online_login_succeeded)
        self._login_worker.failed.connect(self._online_login_failed)
        self._login_worker.succeeded.connect(self._login_thread.quit)
        self._login_worker.failed.connect(self._login_thread.quit)
        self._login_thread.finished.connect(self._login_finished)
        self._login_thread.finished.connect(self._login_thread.deleteLater)
        self._login_thread.start()

    def _online_login_succeeded(self, session: CloudAuthSession) -> None:
        """认证成功后回到GUI线程进入主界面。"""
        submitted = self._submitted_login
        password = (submitted[1] if submitted and
                    submitted[0].strip().casefold() == session.username.strip().casefold() else "")
        self._complete_login(session, password)

    def _online_login_failed(self, message: str) -> None:
        """以统一提示框展示网络或账号错误。"""
        show_notice(self, "在线登录失败", message, level="warning")

    def _login_finished(self) -> None:
        """回收认证线程并恢复登录按钮，允许用户再次尝试。"""
        self._login_worker = None
        self._submitted_login = None
        self._login_thread = None
        self.online_button.setEnabled(True)
        self.online_button.setText("在线登录")

    def offline_login(self) -> None:
        """校验账号、密码、本机标识和离线许可证。"""
        try:
            username, password = self._credentials()
            self._complete_login(self.service.offline_login(username, password))
        except Exception as exc:
            show_notice(self, "离线登录失败", str(exc), level="warning")

    def import_license(self) -> None:
        """处理import license对应的业务流程。"""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择离线许可证", str(runtime_root()), "CAN许可证 (*.canlic)"
        )
        if not path:
            return
        try:
            username, password = self._credentials()
            source = Path(path)
            # 先完成解密、验签和账号密码校验，再复制到程序固定目录。
            session = self.service.offline_login(username, password, source)
            installed = self.service.licenses.install(source.read_bytes())
            show_notice(
                self, "许可证已导入", f"许可证已保存至：\n{installed}",
                file_path=installed,
            )
            self._complete_login(session)
        except Exception as exc:
            show_notice(self, "许可证无效", str(exc), level="warning")

    def _complete_login(self, session: CloudAuthSession, password: str | None = None) -> None:
        """在线、离线及导入认证成功后统一记忆；密码始终由Windows加密，不绕过授权。"""
        self._login_memory.authenticated(
            session.username, self.password.text() if password is None else password)
        self.authenticated(session)

    def _style(self) -> None:
        """执行style内部辅助逻辑。"""
        self.setStyleSheet("""
            #background { border-radius: 12px; border: 1px solid #b9c9dc; }
            QFrame#card { background: rgba(255, 255, 255, 42); border: none; }
            QLabel { color: #40516a; font-size: 13px; }
            QLabel#title { color: #243d61; font-size: 21px; font-weight: 600;
                           margin: 3px 0 13px; }
            QLabel#heading { font-size: 17px; font-weight: 600; margin-bottom: 5px; }
            QLabel#statusText { padding: 5px 2px; color: #566b84; }
            QLineEdit { min-height: 40px; padding: 0 12px; border: 1px solid #cad8e8;
                        border-radius: 8px; background: white; font-size: 14px; }
            QLineEdit:focus { border-color: #2584df; }
            QPushButton { min-height: 38px; border-radius: 8px; font-size: 13px; }
            QPushButton#primary { color: white; background: #2584df; border: none; }
            QPushButton#primary:hover { background: #1374ce; }
            QPushButton#secondary { color: #236ca8; background: white;
                                    border: 1px solid #75aee0; }
            QPushButton#secondary:hover { background: #e9f4fd; }
            QPushButton#action { min-height: 32px; padding: 0 6px; color: #217ac0;
                                 background: white; border: 1px solid #b8d3ec;
                                 border-radius: 7px; font-size: 12px; }
            QPushButton#action:hover { background: #e1effc; }
            QFrame#separator { color: #d4e0ec; margin: 2px 0; }
            QPushButton#windowButton, QPushButton#closeButton {
                width: 34px; height: 28px; border: none; border-radius: 5px;
                background: transparent;
            }
            QPushButton#windowButton:hover { background: rgba(255,255,255,120); }
            QPushButton#closeButton:hover { background: #e95b64; }
        """)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """仅允许从顶部标题区域拖动无边框窗口。"""
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 55:
            self._drag_position = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """处理鼠标移动并更新拖动交互。"""
        if self._drag_position is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt接口命名
        """处理鼠标释放并结束当前交互。"""
        self._drag_position = None
        event.accept()
