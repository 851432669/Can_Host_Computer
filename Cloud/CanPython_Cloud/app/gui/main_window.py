"""CAN 升级工具主窗口。"""

from __future__ import annotations

import os
import tempfile
import time
import sys
from pathlib import Path
from ..software_version import SOFTWARE_VERSION, software_title

from PyQt6.QtCore import QObject, QSize, QSettings, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..auth.permissions import RolePermissions, permissions_for_role
from ..cloud_auth.models import CloudAuthSession
from ..storage import LocalAuditStore
from ..storage.account_scope import account_scope
from ..cloud_auth.server_config import cloud_server_url
from ..sync.outbox import CloudOutbox
from ..sync.qt_worker import CloudSyncThread
from .config import (
    BOOT_AUTO_RECOVERY_SECONDS,
    CHANNEL_OPTIONS,
    INTERFACES,
    bitrate_value,
)
from .workers import OperationWorker
from .pages import ConnectionPage, FlashPage, UserPage
from .resources import icon_path
from ..presentation.can_failures import can_failure_message
from ..presentation.device_status import device_status_text
from .upgrade_progress import UpgradeProgressView
from .pages.diagnostics_page import DiagnosticsPage
from .diagnostics_controller import DiagnosticsController
from .device_controller import DeviceController
from .flash_audit_controller import FlashAuditController


def application_icon_path() -> Path:
    """兼容源码运行和PyInstaller单文件运行的统一图标路径。"""
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return bundle_root / "icons" / "logo_app.ico"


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


class _CloudPresenceSignals(QObject):
    """把后台心跳结果安全投递到Qt主线程。"""

    session_updated = pyqtSignal(object)
    authorization_lost = pyqtSignal(str)


class _MirroredLabel:
    """把状态文本同步到连接页和烧录页，控制逻辑无需关心页面数量。"""

    def __init__(self, *labels: QLabel) -> None:
        """初始化 _MirroredLabel，保存依赖并建立默认状态。"""
        self.labels = labels

    def setText(self, text: str) -> None:
        """更新setText相关数据或处理结果。"""
        for label in self.labels:
            label.setText(text)


class MainWindow(FlashAuditController, DeviceController, DiagnosticsController, QMainWindow):
    """CAN升级主窗口；账号来源可以是云端在线会话或机器许可证会话。"""

    def __init__(
        self, session: CloudAuthSession | None = None,
        logout_callback=None, cloud_service=None,
    ) -> None:
        """初始化 MainWindow，保存依赖并建立默认状态。"""
        super().__init__()
        self._auth_session = session
        self._operator_username = session.username if session else "LOCAL"
        # 无登录会话时采用普通用户最小权限，不能因为角色缺失而开放App切换。
        self._permissions: RolePermissions = permissions_for_role(
            session.role if session else "USER"
        )
        self.setWindowTitle(
            software_title("STM32 CAN升级工具 Cloud") + f" - {self._operator_username}"
            if session else software_title("STM32 CAN升级工具 Cloud")
        )
        self.setWindowIcon(QIcon(str(application_icon_path())))
        # 默认采用宽屏工作区；仍允许缩放和最大化，不固定用户的屏幕分辨率。
        self.resize(1280, 800)
        self.setMinimumSize(1040, 700)
        self._logout_callback = logout_callback
        self._cloud_service = cloud_service
        self._thread: QThread | None = None
        self._worker: OperationWorker | None = None
        self._operation_name = ""
        self._connected = False
        self._current_mode = ""
        self._probe_running = False
        self._operation_running = False
        self._disconnect_requested = False
        self._logout_pending = False
        self._pending_operation: str | None = None
        self._requested_operations: set[str] = set()
        self._last_flash_failed = False
        self._boot_recovery_deadline: float | None = None
        # 明确使用INI文件，避免Windows注册表权限或打包方式影响记忆功能。
        self._settings = QSettings(
            str(gui_settings_path()), QSettings.Format.IniFormat)
        self._audit_store = LocalAuditStore(scope=account_scope(
            session, "cloud", getattr(session, "server_url", "") or cloud_server_url()))
        self._cloud_outbox = CloudOutbox(scope=self._audit_store.scope)
        self._sync_thread: CloudSyncThread | None = None
        self._session_id: str | None = None
        self._active_upgrade_id: str | None = None
        self._active_upgrade_started_at: float | None = None
        self._build_ui()
        if getattr(self._audit_store.scope, "recovery_error", ""):
            self.log.appendPlainText("管理员跨机日志恢复文件未准备好：" + self._audit_store.scope.recovery_error)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1000)
        self._poll_timer.timeout.connect(self.probe_status)
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(250)
        self._countdown_timer.timeout.connect(self._update_boot_countdown)
        self._countdown_timer.start()
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(15_000)
        self._sync_timer.timeout.connect(self._sync_cloud_records)
        if session and getattr(session, "access_token", None):
            # 上次异常退出产生的中断记录也会补入队列；event_id确保重复扫描安全。
            self._enqueue_recovered_cloud_records()
            self._sync_timer.start()
            QTimer.singleShot(0, self._sync_cloud_records)

    def _build_ui(self) -> None:
        """组装四页式外壳；诊断、烧录、连接及用户页面分别维护。"""
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        navigation = QWidget()
        navigation.setObjectName("navigation")
        navigation.setFixedWidth(178)
        navigation_layout = QVBoxLayout(navigation)
        navigation_layout.setContentsMargins(14, 22, 14, 18)
        brand = QLabel("STM32 CAN\n升级工具")
        brand.setObjectName("brand")
        navigation_layout.addWidget(brand)

        self.connection_page = ConnectionPage(
            self.connect_can, self._query_usage_history
        )
        self.flash_page = FlashPage(
            self.choose_firmware,
            self.start_operation,
            self._permissions,
        )
        fallback_session = self._auth_session or CloudAuthSession(
            self._operator_username, "", "USER", "", "", "OFFLINE"
        )
        self.user_page = UserPage(fallback_session, self.logout, self._cloud_service)
        self.diagnostics_page = DiagnosticsPage(self.request_diagnostics)
        self.page_stack = QStackedWidget()
        for page in (self.connection_page, self.flash_page, self.diagnostics_page, self.user_page):
            self.page_stack.addWidget(page)

        nav_items = (
            ("CAN连接", "cil-link.png", 0),
            ("固件烧录", "cil-arrow-circle-bottom.png", 1),
            ("设备诊断", "cil-power-standby.png", 2),
            ("用户中心", "cil-user.png", 3),
        )
        self.navigation_buttons: list[QPushButton] = []
        for text, asset, index in nav_items:
            button = QPushButton(text)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setIcon(QIcon(str(icon_path(asset))))
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(
                lambda checked=False, page_index=index: self._show_page(page_index)
            )
            navigation_layout.addWidget(button)
            self.navigation_buttons.append(button)
        navigation_layout.addStretch(1)
        layout.addWidget(navigation)
        layout.addWidget(self.page_stack, 1)

        # 为现有控制逻辑提供稳定控件接口，避免页面重构改变CAN协议行为。
        self.interface = self.connection_page.interface
        self.channel = self.connection_page.channel
        self.bitrate = self.connection_page.bitrate
        self.connect_button = self.connection_page.connect_button
        self.firmware = self.flash_page.firmware
        self.flash_button = self.flash_page.flash_button
        self.jump_button = self.flash_page.jump_button

        self.reset_button = self.flash_page.reset_button
        self.rollback_button = self.flash_page.rollback_button
        self.progress = self.flash_page.progress
        self.progress_bar = self.flash_page.progress_bar
        self._upgrade_progress = UpgradeProgressView(self.progress, self.progress_bar)
        self.log = self.flash_page.log
        self.connection_status = _MirroredLabel(
            self.connection_page.connection_status,
            self.flash_page.connection_status,
            self.diagnostics_page.connection_status,
        )
        self.mode_status = _MirroredLabel(
            self.connection_page.mode_status, self.flash_page.mode_status,
            self.diagnostics_page.mode_status,
        )
        self.auto_recovery_status = _MirroredLabel(
            self.connection_page.auto_recovery_status,
            self.flash_page.auto_recovery_status,
        )
        self.hardware_status = _MirroredLabel(
            self.connection_page.hardware_status, self.flash_page.hardware_status,
            self.diagnostics_page.hardware_status,
        )

        self._initialize_device_ui()
        self.interface.currentTextChanged.connect(self.update_channel_options)
        self.update_channel_options(self.interface.currentText())
        self._restore_last_selections()
        # 恢复完成后再绑定保存信号，避免初始化控件时覆盖上一次配置。
        self.interface.currentTextChanged.connect(self._save_last_selections)
        self.channel.currentTextChanged.connect(self._save_last_selections)
        self.bitrate.currentTextChanged.connect(self._save_last_selections)
        self.firmware.textChanged.connect(self._save_last_selections)
        self.target_device.currentIndexChanged.connect(self._save_last_selections)
        self._show_page(0)
        self._apply_style()
        self.connection_page.usage_history.record_requested.connect(self._show_trace_report)
        self.refresh_usage_history()

    def update_cloud_session(self, session: CloudAuthSession) -> None:
        """在线心跳同步授权后刷新当前内存会话与用户中心。"""
        self._auth_session = session
        self.user_page.update_session(session)

    def _show_page(self, index: int) -> None:
        """绑定或切换show page相关数据或处理结果。"""
        self._diagnostics_availability()
        self.page_stack.setCurrentIndex(index)
        for button_index, button in enumerate(self.navigation_buttons):
            button.setChecked(button_index == index)

    def refresh_usage_history(self) -> None:
        """刷新持久化烧录记录；读取失败不影响CAN操作。"""
        try:
            self.connection_page.refresh_history()
        except Exception as exc:
            self.log.appendPlainText("使用日志读取失败：" + str(exc))

    def _query_usage_history(
        self, start_ms: int | None, end_ms: int | None,
        hardware_id: str, page: int, page_size: int,
    ) -> dict[str, object]:
        """作为GUI与存储层之间的接口，页面不直接依赖SQLite实现。"""
        return self._audit_store.query_usage_logs(
            start_ms, end_ms, hardware_id, page, page_size
        )

    def logout(self) -> None:
        """仅烧录期间禁止退出；其他状态自动断开CAN后返回登录页。"""
        if self._operation_running and self._operation_name == "flash":
            QMessageBox.warning(self, "退出登录", "固件烧录进行中，暂不能退出登录")
            return
        if self._operation_running:
            # 状态轮询或短命令即将结束，等待工作线程释放CAN句柄后再关闭窗口。
            self._logout_pending = True
            self._disconnect_requested = True
            self._pending_operation = None
            self._requested_operations.clear()
            self._poll_timer.stop()
            self.connection_status.setText("正在断开CAN并退出…")
            return
        self._perform_logout()

    def _perform_logout(self) -> None:
        """清理CAN连接状态和审计会话，再交给应用层完成账号退出。"""
        self._logout_pending = False
        if self._connected:
            self._disconnect_can_state("退出登录，自动断开CAN")
        self._finish_audit_session("退出登录")
        if self._logout_callback is not None:
            self._logout_callback(self)
        else:
            self.close()

    def _operation_thread_finished(self) -> None:
        """CAN线程释放硬件句柄后执行之前挂起的退出请求。"""
        if self._logout_pending:
            self._perform_logout()

    def _apply_style(self) -> None:
        """创建或保存apply style相关数据或处理结果。"""
        self.setStyleSheet("""
            QMainWindow { background: #f4f7fb; }
            QWidget#navigation { background: #1f2d3d; }
            QLabel#brand { color: white; font-size: 20px; font-weight: 600; padding: 8px; }
            QPushButton#navButton {
                color: #dce6f2; text-align: left; padding: 12px 14px;
                border: none; border-radius: 8px; font-size: 15px;
            }
            QPushButton#navButton:hover { background: #30465f; }
            QPushButton#navButton:checked { background: #2f80ed; color: white; }
            QLabel#pageTitle { color: #24364b; font-size: 22px; font-weight: 600; }
            QGroupBox {
                background: white; border: 1px solid #dbe3ec; border-radius: 8px;
                margin-top: 12px; padding-top: 10px; font-weight: 600;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
            QLineEdit, QComboBox, QPushButton { min-height: 30px; }
            QPushButton#dateRangeButton {
                background: white; border: 1px solid #cfd9e5; border-radius: 6px;
                padding: 0 10px; text-align: left; color: #33465d;
            }
            QPushButton#dateRangeButton:hover { border-color: #2f80ed; }
            QFrame#dateRangePopup {
                background: white; border: 1px solid #cfd9e5; border-radius: 7px;
            }
            QPushButton#primaryButton {
                color: white; background: #2f80ed; border: none;
                border-radius: 6px; padding: 0 18px;
            }
            QFrame#userCard { background: white; border: 1px solid #dbe3ec; border-radius: 12px; }
            QPushButton#dangerButton { color: white; background: #d9534f; border: none; border-radius: 6px; }
        """)

    def _restore_last_selections(self) -> None:
        """恢复上次使用的适配器、通道、波特率和固件文件。"""
        self._restore_device_target()
        interface_name = str(self._settings.value("can/interface", ""))
        if self.interface.findText(interface_name) >= 0:
            self.interface.setCurrentText(interface_name)
        self.update_channel_options(self.interface.currentText())
        channel_name = str(self._settings.value("can/channel", ""))
        if self.channel.findText(channel_name) >= 0:
            self.channel.setCurrentText(channel_name)
        bitrate_name = str(self._settings.value("can/bitrate", "125 kbps"))
        if self.bitrate.findText(bitrate_name) >= 0:
            self.bitrate.setCurrentText(bitrate_name)
        # 旧版记忆的 BIN 路径不能继续作为本次默认固件；不删除原文件。
        previous_firmware = str(self._settings.value("firmware/path", ""))
        self.firmware.setText(previous_firmware if Path(previous_firmware).suffix.lower() == ".hex" else "")

    def _save_last_selections(self, *_args) -> None:
        """把界面选择写入Qt本地设置；不保存密钥内容。"""
        self._settings.setValue("can/interface", self.interface.currentText())
        self._settings.setValue("can/channel", self.channel.currentText())
        self._settings.setValue("can/bitrate", self.bitrate.currentText())
        self._settings.setValue("firmware/path", self.firmware.text().strip())
        self._remember_device_target()
        self._settings.sync()

    def update_channel_options(self, interface_name: str) -> None:
        """更新update channel options相关数据或处理结果。"""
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
        """打开 HEX 文件选择器，供固件烧录页调用。"""
        current = self.firmware.text().strip()
        initial_path = current if current else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 HEX 固件", initial_path, "HEX 固件 (*.hex)"
        )
        if path:
            self.firmware.setText(path)

        """选择并校验固件加密密钥文件。"""
    def _start(self, operation: str) -> None:
        """创建或保存start相关数据或处理结果。"""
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
        audit_request = None
        if operation in ("flash", "jump", "reset", "rollback"):
            # 从真正启动烧录线程的时刻计时，排队等待时间不计入烧录耗时。
            try:
                audit_request = self._start_audit_upgrade()
            except (ValueError, OSError) as exc:
                self._requested_operations.discard(operation)
                QMessageBox.warning(self, "烧录前检查", str(exc))
                return
            if operation == "flash":
                self._active_upgrade_started_at = time.monotonic()
        self._thread = QThread(self)
        self._worker = OperationWorker(operation, INTERFACES[self.interface.currentText()],
                                       self.channel.currentText().strip(),
                                       bitrate_value(self.bitrate.currentText()),
                                       self.firmware.text().strip(), audit_request=audit_request)
        self._operation_name = operation
        self._upgrade_progress.begin(operation)
        self._operation_running = True
        if operation.startswith("diagnostics_"):
            self._diagnostics_begin(operation)
        elif operation not in ("probe", "connect"):
            self.diagnostics_page.invalidate(reason="设备操作后需重新查询")
        self._diagnostics_availability()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.update_progress)
        self._worker.audit_started.connect(self._flash_audit_started)
        self._worker.trace_finished.connect(self._trace_finished)
        self._worker.finished.connect(self.operation_finished)
        self._worker.failed.connect(self.operation_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.finished.connect(self._operation_thread_finished)
        # 状态轮询期间允许点击功能按钮；点击会排队并在轮询结束后立即执行。
        if operation != "probe":
            self._set_busy(True, operation)
        self._thread.start()

    @staticmethod
    def _operation_text(operation: str) -> str:
        """执行operation text内部辅助逻辑。"""
        return {
            "flash": "烧录并运行App",
            "jump": "运行App",
            "reset": "App复位到Boot",
            "rollback": "回滚上一版本",
            "diagnostics_all": "查询全部模块",
            "diagnostics_ec200u": "查询4G模块",
            "diagnostics_gnss": "查询定位模块",
            "diagnostics_eeprom": "查询EEPROM",
            "diagnostics_test": "EEPROM写入验证",
        }.get(operation, operation)

    def _set_connection_selectors_enabled(self, enabled: bool) -> None:
        """更新set connection selectors enabled相关数据或处理结果。"""
        self.interface.setEnabled(enabled)
        self.channel.setEnabled(enabled)
        self.bitrate.setEnabled(enabled)
        self.target_device.setEnabled(enabled)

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
            self.mode_status.setText(device_status_text(f"当前状态：App 模式{suffix}"))
            self._clear_boot_countdown()

    def _clear_boot_countdown(self) -> None:
        """清理clear boot countdown相关数据或处理结果。"""
        self._boot_recovery_deadline = None
        self.auto_recovery_status.setText("自动恢复：--")

    def _update_boot_countdown(self) -> None:
        """更新update boot countdown相关数据或处理结果。"""
        if self._boot_recovery_deadline is None:
            return
        remaining = max(0, int(self._boot_recovery_deadline - time.monotonic() + 0.999))
        self.auto_recovery_status.setText(f"自动恢复：{remaining}s")

    def _run_pending_operation(self, delay_ms: int = 0) -> None:
        """执行run pending operation内部辅助逻辑。"""
        operation = self._pending_operation
        self._pending_operation = None
        if operation and self._connected and not self._disconnect_requested:
            # 排队期间可能刚读到不兼容设备，实际发送前必须再检查一次。
            if not self._allow_device_operation(operation):
                self._requested_operations.discard(operation)
                return
            # 此操作在首次点击时已经完成校验并持有请求锁，直接启动即可。
            QTimer.singleShot(delay_ms, lambda op=operation: self._start(op))

    def connect_can(self) -> None:
        """按照界面选择连接 CAN 适配器并启动状态轮询。"""
        if self._connected:
            self._disconnect_can_state("用户断开CAN")
            return
        self._disconnect_requested = False
        # 建立连接期间固定本次参数，避免后台线程打开硬件时用户改动配置。
        if INTERFACES[self.interface.currentText()] == "virtual":
            from ..simulation.samples import copy_samples
            try:
                samples = copy_samples()
                selected = Path(self.firmware.text())
                if samples and (not selected.is_file() or selected.suffix.lower() != ".hex"):
                    self.firmware.setText(str(samples[0]))
            except OSError as exc:
                self.log.appendPlainText("Virtual CAN 示例固件读取失败：" + str(exc))
        self._set_connection_selectors_enabled(False)
        self.connect_button.setEnabled(False)
        self._start("connect")

    def _disconnect_can_state(self, reason: str) -> None:
        """统一清理CAN界面与审计状态，供手动断开和退出登录复用。"""
        self._finish_audit_session(reason)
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
        self._clear_device_identity()
        self.connect_button.setText("连接并识别")
        self.log.appendPlainText("CAN已断开")
        self.diagnostics_page.invalidate(reason="CAN已断开，原数据失效")
        self._diagnostics_availability()

    def update_progress(self, done: int, total: int) -> None:
        """后台传输计数交给显示层，完整校验和 App 确认前进度最多 99%。"""
        self._upgrade_progress.update_transfer(done, total)

    def probe_status(self) -> None:
        """查询 STM32 当前 Boot/App 状态及运行分区。"""
        if self._connected and not self._probe_running and not self._operation_running:
            self._probe_running = True
            self._start("probe")

    def start_operation(self, operation: str) -> None:
        """校验前置条件并启动升级控制操作。"""
        if operation == "rollback" and not self._permissions.can_switch_app:
            # 页面隐藏是交互层限制，此处再做一次控制器校验，防止脚本或误调用绕过。
            QMessageBox.warning(self, "权限不足", "普通用户不能使用固件回滚功能")
            return
        if not self._connected:
            QMessageBox.warning(self, "CAN状态", "请先连接CAN硬件")
            return
        if not self._allow_device_operation(operation):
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
        if operation == "flash":
            # 先阻止无效格式，再排队或创建工作线程，避免误发送升级命令。
            firmware_path = Path(self.firmware.text().strip())
            if firmware_path.suffix.lower() != ".hex" or not firmware_path.is_file():
                QMessageBox.warning(self, "固件文件", "请选择有效的 HEX 固件文件（.hex）")
                return
        if operation == "rollback" and self._last_flash_failed:
            QMessageBox.warning(
                self, "禁止固件回滚",
                "最近一次烧录未成功，Secondary中的镜像可能不完整，不能执行回滚。\n"
                "请先重新烧录成功，再由Bootloader建立可回退版本。",
            )
            return
        if operation == "rollback":
            answer = QMessageBox.question(
                self, "确认回滚上一版本",
                "确定要回滚到上一版本吗？",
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
        """更新finish audit session相关数据或处理结果。"""
        if self._session_id is None:
            return
        try:
            self._audit_store.finish_session(self._session_id, reason)
            hook = getattr(self, "_enqueue_cloud_trace", None)
            if hook is not None:
                hook(self._session_id)
        except Exception as exc:
            self.log.appendPlainText("本地记录写入失败：" + str(exc))
        finally:
            self._session_id = None

    def _finish_audit_upgrade(self, success: bool,
                              error_message: str = "") -> float | None:
        """保存烧录结果；失败耗时在界面显示失败，不再把-1作为展示内容。"""
        elapsed_seconds = (
            max(0.0, time.monotonic() - self._active_upgrade_started_at)
            if self._active_upgrade_started_at is not None else 0.0
        )
        finished_upgrade_id = self._active_upgrade_id
        try:
            if self._active_upgrade_id is not None:
                self._audit_store.finish_upgrade(
                    self._active_upgrade_id, success, error_message,
                    elapsed_seconds if success else None,
                )
        except Exception as exc:
            self.log.appendPlainText("本地记录写入失败：" + str(exc))
        finally:
            self._active_upgrade_id = None
            self._active_upgrade_started_at = None
            self.refresh_usage_history()
        if finished_upgrade_id is not None:
            self._enqueue_cloud_record(finished_upgrade_id)
            self._sync_cloud_records()
        return round(elapsed_seconds, 3) if success else None

    def _enqueue_cloud_record(self, upgrade_id: str) -> None:
        """本地事务完成后再入云同步队列；失败只记日志，不影响CAN烧录结果。"""
        if not self._auth_session:
            return
        try:
            snapshot = self._audit_store.cloud_flash_snapshot(
                upgrade_id, self._auth_session.machine_id
            )
            if snapshot:
                self._cloud_outbox.enqueue(upgrade_id, "FLASH_RECORD", snapshot)
        except Exception as exc:
            self._audit_store.logger.warning("烧录记录加入补传队列失败：%s", exc)

    def _enqueue_cloud_trace(self, task_id: str) -> None:
        """详细轨迹只入队引用；日志落盘失败不能影响已完成的固件升级结果。"""
        try:
            import json
            row = self._audit_store.connection.execute(
                "SELECT context_json FROM trace_tasks WHERE task_id=?", (task_id,)).fetchone()
            if not row or json.loads(row[0]).get("backend") in ("virtual", "simulated"):
                return
            self._cloud_outbox.enqueue("trace:" + task_id, "TRACE_DATA", {"task_id": task_id})
        except Exception as exc:
            self._audit_store.logger.warning("详细轨迹入队失败：%s", type(exc).__name__)

    def _enqueue_recovered_cloud_records(self) -> None:
        """启动时恢复上次崩溃记录，并安全地重放尚未同步的数据。"""
        try:
            import json
            events = []
            for snapshot in self._audit_store.cloud_flash_snapshots(
                self._auth_session.machine_id
            ):
                events.append((str(snapshot["event_id"]), "FLASH_RECORD", snapshot))
            for task_id, context in self._audit_store.connection.execute(
                    """SELECT task_id,context_json FROM trace_tasks WHERE result<>'RUNNING'
                       AND synced=0 AND details_purged=0 LIMIT 200"""):
                if json.loads(context).get("backend") not in ("virtual","simulated"):
                    events.append(("trace:"+task_id,"TRACE_DATA",{"task_id":task_id}))
            self._cloud_outbox.enqueue_many(events)
        except Exception as exc:
            self._audit_store.logger.warning("历史烧录记录恢复入队失败：%s", exc)

    def _sync_cloud_records(self) -> None:
        """在线会话后台补传；离线登录没有访问令牌，只保留本地队列。"""
        session = self._auth_session
        access_token = getattr(session, "access_token", None) if session else None
        if not session or not access_token or self._sync_thread is not None:
            return
        self._enqueue_recovered_cloud_records()
        self._sync_thread = CloudSyncThread(
            getattr(session, "server_url", "") or cloud_server_url(),
            access_token,
            self,
            scope=self._audit_store.scope,
        )
        self._sync_thread.finished.connect(self._cloud_sync_finished)
        self._sync_thread.start()

    def _cloud_sync_finished(self) -> None:
        """执行cloud sync finished内部辅助逻辑。"""
        if self._sync_thread is not None:
            self._sync_thread.deleteLater()
            self._sync_thread = None

    def _set_busy(self, busy: bool, operation: str = "") -> None:
        """更新set busy相关数据或处理结果。"""
        self._diagnostics_availability()
        self.connect_button.setEnabled(not busy)
        # 烧录协议不能被其他命令打断；普通短命令执行时仍允许下一条命令排队。
        actions_enabled = not (busy and operation == "flash")
        for widget in (self.flash_button, self.jump_button,
                       self.reset_button, self.rollback_button):
            widget.setEnabled(actions_enabled)
        self._apply_device_guard()

    def operation_finished(self, result: object) -> None:
        """收尾成功操作并刷新设备状态和审计记录。"""
        operation = self._operation_name
        self._operation_running = False
        if operation not in ("connect", "probe"):
            self._requested_operations.discard(operation)
        if operation != "probe":
            self._set_busy(False)
        self._thread = None
        if operation.startswith("diagnostics_"):
            self._diagnostics_availability()
            self._diagnostics_result(result)
            self._run_pending_operation()
            return
        if operation in ("connect", "probe"):
            if self._disconnect_requested:
                self._connected = False
                self._probe_running = False
                self.connection_status.setText("未连接")
                self.mode_status.setText("当前模式/App：未知")
                self.hardware_status.setText("STM32硬件信息：未知")
                self._clear_device_identity()
                self.connect_button.setText("连接并识别")
                self._set_connection_selectors_enabled(True)
                self._clear_boot_countdown()
                return
            mode, info = result
            self._connected = True
            self._probe_running = False
            if self._current_mode != str(mode):
                self._audit_mode_changed(str(mode))
            self._current_mode = str(mode)
            if not str(mode).startswith("App 模式"):
                self.diagnostics_page.invalidate(reason="当前非App模式，原数据失效")
            self._diagnostics_availability()
            self.connection_status.setText(
                "Virtual CAN 已连接（模拟设备）"
                if INTERFACES[self.interface.currentText()] == "virtual" else "CAN已连接"
            )
            self.connect_button.setText("断开CAN")
            self._set_connection_selectors_enabled(False)
            self.mode_status.setText(f"当前状态：{device_status_text(str(mode))}")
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
            self._refresh_device_identity(str(mode), info)
            self._poll_timer.start()
            if operation == "connect":
                self.log.appendPlainText(f"CAN连接成功，{device_status_text(str(mode))}")
                self._start_audit_session(str(mode), info)
            self._run_pending_operation()
            return
        result_data = result if isinstance(result, dict) else {"message": str(result)}
        flash_duration: float | None = None
        if operation == "flash":
            flash_duration = self._finish_audit_upgrade(True)
            self._last_flash_failed = False
        self.connection_status.setText("CAN操作完成")
        message = str(result_data.get("message", "CAN操作完成"))
        if flash_duration is not None:
            message += f"；烧录耗时：{flash_duration:.3f} 秒"
        self.log.appendPlainText(device_status_text(message))
        # 先写成功日志，再让进度显示层进入最终 100% 状态。
        self._upgrade_progress.succeed(operation)
        mode_hint = str(result_data.get("mode", ""))
        if mode_hint:
            self._set_mode_hint(mode_hint, str(result_data.get("slot", "")))
        # Boot/App状态变化后给STM32短暂的稳定时间，再执行已排队的下一条命令。
        if self._pending_operation:
            self._run_pending_operation(350)
        else:
            self._poll_timer.start()

    def operation_failed(self, message: str) -> None:
        """记录失败原因并恢复界面可操作状态。"""
        operation = self._operation_name
        # 诊断原文先写入开发日志和审计，再生成供用户阅读的处理建议。
        self._audit_store.logger.warning("CAN operation=%s diagnostic=%s", operation, message)
        self._operation_running = False
        if operation not in ("connect", "probe"):
            self._requested_operations.discard(operation)
        if operation != "probe":
            self._set_busy(False)
        self._thread = None
        if operation.startswith("diagnostics_"):
            self._diagnostics_availability()
            self._diagnostics_error(message)
            self._run_pending_operation()
            return
        if operation == "flash":
            self._finish_audit_upgrade(False, message)
            self._last_flash_failed = True
        message = can_failure_message(operation, message)
        self._upgrade_progress.fail(operation)
        if operation in ("connect", "probe"):
            self._probe_running = False
            self._clear_device_identity()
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
        # 隐藏窗口不等于销毁；退出后必须停止计时器，不能继续轮询已关闭的会话。
        self._poll_timer.stop()
        self._countdown_timer.stop()
        self._upgrade_progress.stop()
        self._save_last_selections()
        self._finish_audit_upgrade(False, "上位机关闭，烧录未完成")
        self._finish_audit_session("关闭上位机")
        self._audit_store.close()
        self._cloud_outbox.close()
        # 补传线程最多等待HTTP超时；关闭时请求中断并短暂等待，避免Qt销毁运行中线程。
        if self._sync_thread is not None and self._sync_thread.isRunning():
            self._sync_thread.requestInterruption()
            self._sync_thread.wait(6000)
        super().closeEvent(event)


def run_gui(server_url: str | None = None, *, local_test: bool = False) -> int:
    """创建 Qt 应用；本地测试模式使用独立数据目录。"""
    auth_data_dir = None
    if local_test:
        from ..cloud_auth.server_config import local_test_data_root

        data_root = local_test_data_root()
        data_root.mkdir(parents=True, exist_ok=True)
        # 审计库、运行日志、界面记忆和补传队列都会读取该集中覆盖目录。
        os.environ["CAN_UPGRADE_DATA_DIR"] = str(data_root)
        auth_data_dir = data_root / "cloud_auth"
    if sys.platform == "win32":
        try:
            # Windows源码运行时显式设置应用标识，避免任务栏沿用python.exe图标。
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "STM32.CAN.CloudUpgrade"
            )
        except (AttributeError, OSError):
            pass
    app = QApplication.instance() or QApplication([])
    app.setApplicationVersion(SOFTWARE_VERSION)
    app.setWindowIcon(QIcon(str(application_icon_path())))
    from ..cloud_auth.service import CloudAuthenticationService
    from ..cloud_auth.presence import CloudPresenceMonitor

    auth_service = CloudAuthenticationService(
        server_url=server_url, data_dir=auth_data_dir,
    )
    presence_signals = _CloudPresenceSignals()
    presence = CloudPresenceMonitor(
        auth_service,
        on_session_updated=presence_signals.session_updated.emit,
        on_authorization_lost=presence_signals.authorization_lost.emit,
    )
    windows: dict[str, QMainWindow] = {}

    def show_login() -> None:
        """绑定或切换show login相关数据或处理结果。"""
        from .cloud_login_window import CloudLoginWindow

        login_window = CloudLoginWindow(auth_service, authenticated, application_icon_path())
        windows["login"] = login_window
        login_window.show()

    def logout(window: MainWindow) -> None:
        """注销当前在线会话并清理本地会话状态。"""
        presence.stop(notify_server=True)
        show_login()
        windows.pop("main", None)
        window.close()

    def authenticated(session: CloudAuthSession) -> None:
        """处理authenticated对应的业务流程。"""
        presence.start(session)
        window = MainWindow(session, logout, auth_service)
        windows["main"] = window
        window.show()
        login = windows.pop("login", None)
        if login is not None:
            login.close()

    def update_online_session(session: CloudAuthSession) -> None:
        """更新update online session相关数据或处理结果。"""
        window = windows.get("main")
        if window is not None:
            window.update_cloud_session(session)

    def authorization_lost(message: str) -> None:
        """服务器确认授权失效后退出主界面，本机许可证已由服务层删除。"""
        presence.stop(notify_server=False)
        window = windows.pop("main", None)
        show_login()
        if window is not None:
            window.close()
        QMessageBox.warning(windows.get("login"), "授权失效", message)

    presence_signals.session_updated.connect(update_online_session)
    presence_signals.authorization_lost.connect(authorization_lost)

    # 登录窗口与主窗口按会话切换，授权服务在整个应用生命周期内保持打开。
    show_login()
    app.aboutToQuit.connect(lambda: presence.stop(notify_server=True))
    app.aboutToQuit.connect(auth_service.close)
    return app.exec()
