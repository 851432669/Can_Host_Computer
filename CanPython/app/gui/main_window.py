"""CAN 升级工具主窗口。"""

from __future__ import annotations

import os
import tempfile
import time
import sys
from pathlib import Path

from PyQt6.QtCore import QSettings, QThread, QTimer, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..auth import AuthSession, LocalAuthorizationService
from ..domain.protocol import DEFAULT_KEY_PATH
from ..storage import LocalAuditStore, collect_firmware_audit
from .config import (
    BITRATE_OPTIONS_KBPS,
    BOOT_AUTO_RECOVERY_SECONDS,
    CHANNEL_OPTIONS,
    INTERFACES,
    bitrate_label,
    bitrate_value,
)
from .workers import OperationWorker


def application_icon_path() -> Path:
    """兼容源码运行和PyInstaller单文件运行的统一图标路径。"""
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return bundle_root / "icons" / "logo_16x16.png"


def gui_settings_path() -> Path:
    """返回界面记忆文件路径，源码和打包后的EXE共用同一套规则。"""
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    if override:
        data_dir = Path(override)
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        data_dir = ((Path(local_app_data) if local_app_data else
                     Path.home() / "AppData" / "Local") /
                    "STM32CANUpgrade" / "data")
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        # 极少数受限环境不能写用户目录时，仍保证程序能够启动。
        data_dir = Path(tempfile.gettempdir()) / "STM32CANUpgrade" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "gui_settings.ini"


class MainWindow(QMainWindow):
    """离线CAN升级主窗口。"""

    def __init__(self, session: AuthSession | None = None) -> None:
        super().__init__()
        self._auth_session = session
        self._operator_username = session.username if session else "LOCAL"
        self.setWindowTitle(
            f"STM32 CAN升级工具 - {self._operator_username}"
            if session else "STM32 CAN升级工具"
        )
        self.setWindowIcon(QIcon(str(application_icon_path())))
        self.resize(920, 620)
        self._thread: QThread | None = None
        self._worker: OperationWorker | None = None
        self._operation_name = ""
        self._connected = False
        self._current_mode = ""
        self._probe_running = False
        self._operation_running = False
        self._disconnect_requested = False
        self._pending_operation: str | None = None
        self._requested_operations: set[str] = set()
        self._last_flash_failed = False
        self._boot_recovery_deadline: float | None = None
        # 明确使用INI文件，避免Windows注册表权限或打包方式影响记忆功能。
        self._settings = QSettings(
            str(gui_settings_path()), QSettings.Format.IniFormat)
        self._audit_store = LocalAuditStore()
        self._session_id: str | None = None
        self._active_upgrade_id: str | None = None
        self._build_ui()
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1000)
        self._poll_timer.timeout.connect(self.probe_status)
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(250)
        self._countdown_timer.timeout.connect(self._update_boot_countdown)
        self._countdown_timer.start()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        account_text = self._operator_username
        if self._auth_session and self._auth_session.display_name:
            account_text += f"（{self._auth_session.display_name}）"
        if self._auth_session:
            account_text += " - " + ("管理员" if self._auth_session.role == "ADMIN" else "普通用户")
        self.account_status = QLabel(f"当前授权账号：{account_text}")
        self.account_status.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.account_status)

        connection = QGroupBox("CAN硬件连接")
        grid = QGridLayout(connection)
        self.interface = QComboBox()
        self.interface.addItems(INTERFACES.keys())
        self.channel = QComboBox()
        self.channel.setEditable(False)
        self.bitrate = QComboBox()
        self.bitrate.addItems([bitrate_label(value) for value in BITRATE_OPTIONS_KBPS])
        self.bitrate.setCurrentText("125 kbps")
        self.connect_button = QPushButton("连接并读取状态")
        self.connect_button.clicked.connect(self.connect_can)
        self.interface.currentTextChanged.connect(self.update_channel_options)
        self.connection_status = QLabel("未连接")
        self.mode_status = QLabel("当前模式/App：未知")
        self.auto_recovery_status = QLabel("自动恢复：--")
        self.hardware_status = QLabel("STM32硬件信息：未知")
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 0)
        grid.setColumnStretch(3, 1)
        grid.addWidget(QLabel("硬件"), 0, 0)
        grid.addWidget(self.interface, 0, 1)
        grid.addWidget(QLabel("通道"), 0, 2,
                       alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.channel, 0, 3)
        grid.addWidget(QLabel("波特率"), 1, 0)
        grid.addWidget(self.bitrate, 1, 1)
        grid.addWidget(self.connect_button, 1, 2, 1, 2)
        grid.addWidget(self.connection_status, 2, 0, 1, 4)
        grid.addWidget(self.mode_status, 3, 0, 1, 4)
        grid.addWidget(self.auto_recovery_status, 4, 0, 1, 4)
        grid.addWidget(self.hardware_status, 5, 0, 1, 4)
        layout.addWidget(connection)

        firmware_box = QGroupBox("固件操作")
        form = QFormLayout(firmware_box)
        self.firmware = QLineEdit()
        browse = QPushButton("选择BIN/HEX")
        browse.clicked.connect(self.choose_firmware)
        firmware_row = QWidget()
        firmware_layout = QGridLayout(firmware_row)
        firmware_layout.setContentsMargins(0, 0, 0, 0)
        firmware_layout.addWidget(self.firmware, 0, 0)
        firmware_layout.addWidget(browse, 0, 1)
        form.addRow("固件文件", firmware_row)
        self.key = QLineEdit(str(DEFAULT_KEY_PATH))
        key_browse = QPushButton("选择密钥")
        key_browse.clicked.connect(self.choose_key)
        key_row = QWidget()
        key_layout = QGridLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.addWidget(self.key, 0, 0)
        key_layout.addWidget(key_browse, 0, 1)
        form.addRow("AES/HMAC密钥", key_row)
        actions = QWidget()
        actions_layout = QGridLayout(actions)
        self.flash_button = QPushButton("烧录并运行App")
        self.flash_button.clicked.connect(lambda: self.start_operation("flash"))
        self.jump_button = QPushButton("运行App")
        self.jump_button.clicked.connect(lambda: self.start_operation("jump"))
        self.reset_button = QPushButton("App复位到Boot")
        self.reset_button.clicked.connect(lambda: self.start_operation("reset"))
        self.rollback_button = QPushButton("App切换")
        self.rollback_button.clicked.connect(lambda: self.start_operation("rollback"))
        actions_layout.addWidget(self.flash_button, 0, 0)
        actions_layout.addWidget(self.jump_button, 0, 1)
        actions_layout.addWidget(self.reset_button, 0, 2)
        actions_layout.addWidget(self.rollback_button, 0, 3)
        form.addRow(actions)
        layout.addWidget(firmware_box)

        progress_row = QWidget()
        progress_layout = QGridLayout(progress_row)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        self.progress = QLabel("分包进度：未开始")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress, 0, 0)
        progress_layout.addWidget(self.progress_bar, 1, 0)
        layout.addWidget(progress_row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)
        self.update_channel_options(self.interface.currentText())
        self._restore_last_selections()
        # 恢复完成后再绑定保存信号，避免初始化控件时覆盖上一次配置。
        self.interface.currentTextChanged.connect(self._save_last_selections)
        self.channel.currentTextChanged.connect(self._save_last_selections)
        self.bitrate.currentTextChanged.connect(self._save_last_selections)
        self.firmware.textChanged.connect(self._save_last_selections)

    def _restore_last_selections(self) -> None:
        """恢复上次使用的适配器、通道、波特率和固件文件。"""
        interface_name = str(self._settings.value("can/interface", ""))
        if interface_name in INTERFACES:
            self.interface.setCurrentText(interface_name)
        self.update_channel_options(self.interface.currentText())
        channel_name = str(self._settings.value("can/channel", ""))
        if self.channel.findText(channel_name) >= 0:
            self.channel.setCurrentText(channel_name)
        bitrate_name = str(self._settings.value("can/bitrate", "125 kbps"))
        if self.bitrate.findText(bitrate_name) >= 0:
            self.bitrate.setCurrentText(bitrate_name)
        self.firmware.setText(str(self._settings.value("firmware/path", "")))

    def _save_last_selections(self, *_args) -> None:
        """把界面选择写入Qt本地设置；不保存密钥内容。"""
        self._settings.setValue("can/interface", self.interface.currentText())
        self._settings.setValue("can/channel", self.channel.currentText())
        self._settings.setValue("can/bitrate", self.bitrate.currentText())
        self._settings.setValue("firmware/path", self.firmware.text().strip())
        self._settings.sync()

    def update_channel_options(self, interface_name: str) -> None:
        backend = INTERFACES.get(interface_name, "pcan")
        values = CHANNEL_OPTIONS[backend]
        current = self.channel.currentText()
        self.channel.blockSignals(True)
        self.channel.clear()
        self.channel.addItems(values)
        if current in values:
            self.channel.setCurrentText(current)
        self.channel.blockSignals(False)

    def choose_firmware(self) -> None:
        current = self.firmware.text().strip()
        initial_path = current if current else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择固件", initial_path, "固件 (*.bin *.hex *.ihx)"
        )
        if path:
            self.firmware.setText(path)

    def choose_key(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择密钥", "", "密钥 (*.hex *.bin);;所有文件 (*.*)")
        if path:
            self.key.setText(path)

    def _start(self, operation: str) -> None:
        if self._operation_running:
            if operation != "probe":
                if self._operation_name == "flash":
                    self.log.appendPlainText("烧录进行中，暂不能执行其他操作")
                elif self._pending_operation == operation:
                    # 状态轮询期间用户可能连续点击同一按钮；队列只保留一份，
                    # 防止重复提示以及同一App切换命令被再次调度。
                    self.connection_status.setText(
                        f"{self._operation_text(operation)}已排队"
                    )
                elif operation != self._operation_name:
                    self._pending_operation = operation
                    self.connection_status.setText("CAN操作排队中")
                    self.log.appendPlainText(f"已排队：{self._operation_text(operation)}")
            return
        self._thread = QThread(self)
        self._worker = OperationWorker(operation, INTERFACES[self.interface.currentText()],
                                       self.channel.currentText().strip(),
                                       bitrate_value(self.bitrate.currentText()),
                                       self.firmware.text().strip(), self.key.text().strip())
        self._operation_name = operation
        self._operation_running = True
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.update_progress)
        self._worker.finished.connect(self.operation_finished)
        self._worker.failed.connect(self.operation_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)
        # 状态轮询期间允许点击功能按钮；点击会排队并在轮询结束后立即执行。
        if operation != "probe":
            self._set_busy(True, operation)
        self._thread.start()

    @staticmethod
    def _operation_text(operation: str) -> str:
        return {
            "flash": "烧录并运行App",
            "jump": "运行App",
            "reset": "App复位到Boot",
            "rollback": "App切换",
        }.get(operation, operation)

    def _set_connection_selectors_enabled(self, enabled: bool) -> None:
        self.interface.setEnabled(enabled)
        self.channel.setEnabled(enabled)
        self.bitrate.setEnabled(enabled)

    def _set_mode_hint(self, mode: str, slot: str = "") -> None:
        """命令应答后立即更新模式，避免下一次轮询前仍使用旧状态。"""
        if mode == "Boot":
            self._current_mode = "Boot 模式"
            self.mode_status.setText("当前状态：Boot 模式")
            self._boot_recovery_deadline = time.monotonic() + BOOT_AUTO_RECOVERY_SECONDS
            self._update_boot_countdown()
        elif mode == "App":
            suffix = f"，当前运行 App {slot}" if slot else ""
            self._current_mode = f"App 模式{suffix}"
            self.mode_status.setText(f"当前状态：App 模式{suffix}")
            self._clear_boot_countdown()

    def _clear_boot_countdown(self) -> None:
        self._boot_recovery_deadline = None
        self.auto_recovery_status.setText("自动恢复：--")

    def _update_boot_countdown(self) -> None:
        if self._boot_recovery_deadline is None:
            return
        remaining = max(0, int(self._boot_recovery_deadline - time.monotonic() + 0.999))
        self.auto_recovery_status.setText(f"自动恢复：{remaining}s")

    def _run_pending_operation(self, delay_ms: int = 0) -> None:
        operation = self._pending_operation
        self._pending_operation = None
        if operation and self._connected and not self._disconnect_requested:
            # 此操作在首次点击时已经完成校验并持有请求锁，直接启动即可。
            QTimer.singleShot(delay_ms, lambda op=operation: self._start(op))

    def connect_can(self) -> None:
        if self._connected:
            self._finish_audit_session("用户断开CAN")
            self._disconnect_requested = True
            self._connected = False
            self._current_mode = ""
            self._pending_operation = None
            self._requested_operations.clear()
            self._last_flash_failed = False
            self._poll_timer.stop()
            self._clear_boot_countdown()
            self._set_connection_selectors_enabled(True)
            self.connection_status.setText("未连接")
            self.mode_status.setText("当前模式/App：未知")
            self.hardware_status.setText("STM32硬件信息：未知")
            self.connect_button.setText("连接并读取状态")
            self.log.appendPlainText("CAN已断开")
            return
        self._disconnect_requested = False
        # 建立连接期间固定本次参数，避免后台线程打开硬件时用户改动配置。
        self._set_connection_selectors_enabled(False)
        self.connect_button.setEnabled(False)
        self._start("connect")

    def update_progress(self, done: int, total: int) -> None:
        total_packets = (total + 3) // 4
        current_packet = (done + 3) // 4 if done else 0
        self.progress.setText(
            f"分包进度：{current_packet}/{total_packets}包（{done}/{total}字节）"
        )
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(min(done, total))

    def probe_status(self) -> None:
        if self._connected and not self._probe_running and not self._operation_running:
            self._probe_running = True
            self._start("probe")

    def start_operation(self, operation: str) -> None:
        if not self._connected:
            QMessageBox.warning(self, "CAN状态", "请先连接CAN硬件")
            return
        if operation in self._requested_operations:
            self.connection_status.setText(
                f"{self._operation_text(operation)}正在执行或已排队"
            )
            return
        if operation == "reset" and self._current_mode.startswith("Boot 模式"):
            QMessageBox.information(self, "Boot模式", "当前已是Boot模式，无需重复发送复位命令")
            return
        if operation == "jump" and self._current_mode.startswith("App 模式"):
            QMessageBox.information(self, "App运行状态", "当前已处于App运行状态")
            return
        if operation == "flash" and not Path(self.firmware.text().strip()).is_file():
            QMessageBox.warning(self, "固件文件", "请选择有效的BIN或HEX文件")
            return
        if operation == "rollback" and self._last_flash_failed:
            QMessageBox.warning(
                self, "禁止App切换",
                "最近一次烧录未成功，另一App槽尚未通过完整校验，不能执行App切换。\n"
                "请先重新烧录成功，或重新连接后由新版Bootloader再次校验。",
            )
            return
        if operation == "rollback":
            answer = QMessageBox.question(
                self, "确认App切换",
                "将切换到另一个合法App槽位，并放弃当前未完成的升级断点。确定继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        # 轮询或上一条短命令尚未结束时，只保留最后一种用户操作。
        if self._operation_running:
            if self._operation_name == "flash":
                self.log.appendPlainText("烧录进行中，暂不能执行其他操作")
                return
            if self._pending_operation and self._pending_operation != operation:
                self._requested_operations.discard(self._pending_operation)
            self._requested_operations.add(operation)
            self._start(operation)
            return
        self._requested_operations.add(operation)
        if operation == "flash":
            self._start_audit_upgrade()
        self._start(operation)

    def _start_audit_session(self, mode: str,
                             device_info: dict[str, object]) -> None:
        """连接成功后建立本地会话；存储异常不能影响CAN操作。"""
        if self._session_id is not None:
            return
        try:
            self._session_id = self._audit_store.start_session(
                self.interface.currentText(), INTERFACES[self.interface.currentText()],
                self.channel.currentText().strip(), bitrate_value(self.bitrate.currentText()),
                mode, device_info, self._operator_username,
            )
        except Exception as exc:
            self.log.appendPlainText("本地记录写入失败：" + str(exc))

    def _finish_audit_session(self, reason: str) -> None:
        if self._session_id is None:
            return
        try:
            self._audit_store.finish_session(self._session_id, reason)
        except Exception as exc:
            self.log.appendPlainText("本地记录写入失败：" + str(exc))
        finally:
            self._session_id = None

    def _start_audit_upgrade(self) -> None:
        if self._session_id is None or self._active_upgrade_id is not None:
            return
        try:
            metadata = collect_firmware_audit(
                self.firmware.text().strip(), self.key.text().strip())
            self._active_upgrade_id = self._audit_store.start_upgrade(
                self._session_id, metadata, self._operator_username)
        except Exception as exc:
            self.log.appendPlainText("本地记录写入失败：" + str(exc))

    def _finish_audit_upgrade(self, success: bool,
                              error_message: str = "") -> None:
        if self._active_upgrade_id is None:
            return
        try:
            self._audit_store.finish_upgrade(
                self._active_upgrade_id, success, error_message)
        except Exception as exc:
            self.log.appendPlainText("本地记录写入失败：" + str(exc))
        finally:
            self._active_upgrade_id = None

    def _set_busy(self, busy: bool, operation: str = "") -> None:
        self.connect_button.setEnabled(not busy)
        # 烧录协议不能被其他命令打断；普通短命令执行时仍允许下一条命令排队。
        actions_enabled = not (busy and operation == "flash")
        for widget in (self.flash_button, self.jump_button,
                       self.reset_button, self.rollback_button):
            widget.setEnabled(actions_enabled)

    def operation_finished(self, result: object) -> None:
        operation = self._operation_name
        self._operation_running = False
        if operation not in ("connect", "probe"):
            self._requested_operations.discard(operation)
        if operation != "probe":
            self._set_busy(False)
        self._thread = None
        if operation in ("connect", "probe"):
            if self._disconnect_requested:
                self._connected = False
                self._probe_running = False
                self.connection_status.setText("未连接")
                self.mode_status.setText("当前模式/App：未知")
                self.hardware_status.setText("STM32硬件信息：未知")
                self.connect_button.setText("连接并读取状态")
                self._set_connection_selectors_enabled(True)
                self._clear_boot_countdown()
                return
            mode, info = result
            self._connected = True
            self._probe_running = False
            self._current_mode = str(mode)
            self.connection_status.setText("CAN已连接")
            self.connect_button.setText("断开CAN")
            self._set_connection_selectors_enabled(False)
            self.mode_status.setText(f"当前状态：{mode}")
            if str(mode).startswith("Boot 模式"):
                if self._boot_recovery_deadline is None:
                    self._boot_recovery_deadline = (
                        time.monotonic() + BOOT_AUTO_RECOVERY_SECONDS)
                self._update_boot_countdown()
            elif str(mode).startswith("App 模式"):
                self._clear_boot_countdown()
            if info:
                self.hardware_status.setText(
                    f"STM32 UID：{info.get('uid', '未知')}；"
                    f"Flash：{info.get('flash_kb', '未知')} KB"
                )
            self._poll_timer.start()
            if operation == "connect":
                self.log.appendPlainText(f"CAN连接成功，{mode}")
                self._start_audit_session(str(mode), info)
            self._run_pending_operation()
            return
        result_data = result if isinstance(result, dict) else {"message": str(result)}
        if operation == "flash":
            self._finish_audit_upgrade(True)
            self._last_flash_failed = False
        self.connection_status.setText("CAN操作完成")
        self.log.appendPlainText(str(result_data.get("message", "CAN操作完成")))
        mode_hint = str(result_data.get("mode", ""))
        if mode_hint:
            self._set_mode_hint(mode_hint, str(result_data.get("slot", "")))
        # Boot/App切换后给STM32短暂的稳定时间，再执行用户已排队的下一条命令。
        if self._pending_operation:
            self._run_pending_operation(350)
        else:
            self._poll_timer.start()

    def operation_failed(self, message: str) -> None:
        operation = self._operation_name
        self._operation_running = False
        if operation not in ("connect", "probe"):
            self._requested_operations.discard(operation)
        if operation != "probe":
            self._set_busy(False)
        self._thread = None
        if operation == "flash":
            self._finish_audit_upgrade(False, message)
            self._last_flash_failed = True
        if operation in ("connect", "probe"):
            self._probe_running = False
            if operation == "connect":
                self._connected = False
                self._set_connection_selectors_enabled(True)
                self.connect_button.setEnabled(True)
            else:
                self.mode_status.setText("当前状态：读取失败（检查CAN连接）")
                self.log.appendPlainText("状态轮询失败：" + message)
                self._run_pending_operation()
                return
        self.connection_status.setText("CAN操作失败")
        self.log.appendPlainText("错误：" + message)
        QMessageBox.critical(self, "操作失败", message)
        self._run_pending_operation()

    def closeEvent(self, event) -> None:
        """正常关闭时补齐会话末尾；异常退出由下次启动自动恢复标记。"""
        self._save_last_selections()
        self._finish_audit_upgrade(False, "上位机关闭，烧录未完成")
        self._finish_audit_session("关闭上位机")
        self._audit_store.close()
        super().closeEvent(event)


def run_gui() -> int:
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(QIcon(str(application_icon_path())))
    auth_service = LocalAuthorizationService()
    windows: dict[str, QMainWindow] = {}

    def authenticated(session: AuthSession) -> None:
        window = MainWindow(session)
        windows["main"] = window
        window.show()
        login = windows.pop("login", None)
        if login is not None:
            login.close()

    # 延迟导入避免登录窗口与主窗口模块互相引用。
    from .login_window import LoginWindow

    login_window = LoginWindow(auth_service, authenticated, application_icon_path())
    windows["login"] = login_window
    login_window.show()
    app.aboutToQuit.connect(auth_service.close)
    return app.exec()
