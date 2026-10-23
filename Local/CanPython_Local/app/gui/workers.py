"""GUI 后台工作线程对象。

所有阻塞 CAN 操作都从 Qt 主线程移到这里，保证按钮和进度条持续响应。
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from ..services.bootloader import CanBootHost
from ..services.diagnostics import DeviceDiagnostics
from ..services.flash_preflight import read_flash_identity
from ..storage.audit import collect_firmware_audit
from ..storage.flash_snapshot import FlashAuditRequest, append_flash_record
from ..domain.protocol import BootloaderError
from ..storage.trace_recorder import TraceRecorder
from ..security.operation_policy import check_worker
import uuid


class OperationWorker(QObject):
    """在 QThread 中执行单个 CAN 操作。"""

    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(int, int)
    audit_started = pyqtSignal(object)
    trace_finished = pyqtSignal(object)

    def __init__(self, operation: str, interface: str, channel: str, bitrate: int,
                 firmware: str = "", audit_request: FlashAuditRequest | None = None,
                 *, authorization_check=None) -> None:
        """初始化 OperationWorker，保存依赖并建立默认状态。"""
        super().__init__()
        self.operation = operation
        self.interface = interface
        self.channel = channel
        self.bitrate = bitrate
        self.firmware = firmware
        self.audit_request = audit_request
        self.authorization_check = authorization_check

    @pyqtSlot()
    def run(self) -> None:
        """执行当前任务并返回处理结果。"""
        host = None
        result: object = None
        error_message = ""
        trace = None
        try:
            check_worker(self.operation, self.authorization_check)
            host = CanBootHost(self.interface, self.channel, self.bitrate)
            if self.audit_request is not None and self.audit_request.database_key:
                trace = TraceRecorder(self.audit_request, str(uuid.uuid4()), self.operation,
                    {"adapter": self.audit_request.interface_name, "channel": self.channel,
                     "backend": self.audit_request.backend, "encoding": "CAN-TRACE-1",
                     "session_id": self.audit_request.session_id,
                     "bitrate": self.bitrate, "firmware": collect_firmware_audit(self.firmware)
                     if self.operation == "flash" else {}})
                host.trace = trace
                host.transport.trace = trace
                trace.step({"flash":"查询设备","rollback":"回滚上一版本",
                            "jump":"运行App","reset":"App复位到Boot"}.get(self.operation, self.operation))
            if self.operation in ("connect", "probe"):
                # CAN适配器打开成功与STM32是否在线是两个独立状态。空载CAN没有ACK，
                # ZLG会报告总线错误，但这不能被误判成USB适配器连接失败。
                info = {}
                try:
                    mode = host.detect_current_slot()
                except Exception as exc:
                    mode = "未识别（CAN总线未连接或STM32无响应）"
                    info["status_error"] = str(exc)
                if str(mode).startswith(("Boot 模式", "App 模式")):
                    try:
                        info.update(host.get_device_info(mode))
                    except Exception:
                        pass
                info["can_channel_info"] = str(
                    getattr(host.bus, "channel_info", self.channel))
                result = (mode, info)
            elif self.operation.startswith("diagnostics_"):
                # 同一线程/句柄串行查询，不能另开总线与烧录、轮询竞争。
                diagnostics = DeviceDiagnostics(host)
                group = self.operation.removeprefix("diagnostics_")
                result = diagnostics.test_eeprom() if group == "test" else diagnostics.read(group)
            elif self.operation == "flash":
                # 同一句柄实时确认本次UID；不读取连接缓存，不向任何历史记录补写信息。
                mode, info = read_flash_identity(host)
                if self.audit_request is not None:
                    try:
                        upgrade_id = append_flash_record(
                            self.audit_request, mode, info, collect_firmware_audit(self.firmware),
                            **({"record_id": trace.task_id} if trace is not None else {}))
                        if trace is not None:
                            trace.context({"mode_before": mode, "device": info})
                    except Exception as exc:
                        raise BootloaderError(
                            "本次尚未开始烧录：无法保存本次设备信息和烧录记录。"
                            "请检查本机数据库目录权限、磁盘空间，重新连接CAN后再试。") from exc
                    self.audit_started.emit({
                        "upgrade_id": upgrade_id, "mode": mode, "device_info": info})
                # 升级服务从内部安全模块获取密钥；工作线程不再传递密钥文件路径。
                host.flash(self.firmware,
                           progress=lambda done, total: self.progress.emit(done, total))
                result = {"message": "烧录完成，已跳转App", "mode": "App"}
            elif self.operation == "jump":
                already_running = host.jump_app()
                result = {
                    "message": ("当前已处于App运行状态" if already_running
                                else "已发送运行App命令"),
                    "mode": "App",
                }
            elif self.operation == "rollback":
                slot = host.rollback_app()
                result = {
                    "message": f"回滚完成：{slot}",
                    "mode": "App", "slot": "Primary",
                }
            else:
                already_boot = host.reset_app_to_boot()
                result = {
                    "message": ("当前已是Boot模式" if already_boot
                                else "已发送App复位到Boot命令"),
                    "mode": "Boot",
                }
        except Exception as exc:
            error_message = str(exc)
        finally:
            if host is not None:
                try:
                    # 必须先释放ZLG设备/通道句柄，再允许GUI启动排队的下一项操作。
                    # 否则状态轮询结束后立即烧写可能与旧句柄关闭过程发生竞争。
                    if trace is not None:
                        trace.step("关闭CAN句柄", phase=False)
                    host.close()
                except Exception as exc:
                    if not error_message:
                        error_message = f"关闭CAN硬件失败：{exc}"
        if trace is not None:
            capture_error = trace.close(not error_message, error_message)
            self.trace_finished.emit({"task_id": trace.task_id, "capture_error": capture_error})
        if error_message:
            self.failed.emit(error_message)
        else:
            self.finished.emit(result)
