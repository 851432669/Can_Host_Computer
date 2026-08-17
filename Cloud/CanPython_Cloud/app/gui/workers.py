"""GUI 后台工作线程对象。

所有阻塞 CAN 操作都从 Qt 主线程移到这里，保证按钮和进度条持续响应。
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from ..domain.protocol import DEFAULT_KEY_PATH
from ..services.bootloader import CanBootHost


class OperationWorker(QObject):
    """在 QThread 中执行单个 CAN 操作。"""

    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(int, int)

    def __init__(self, operation: str, interface: str, channel: str, bitrate: int,
                 firmware: str = "", key: str = "") -> None:
        """初始化 OperationWorker，保存依赖并建立默认状态。"""
        super().__init__()
        self.operation = operation
        self.interface = interface
        self.channel = channel
        self.bitrate = bitrate
        self.firmware = firmware
        self.key = key

    @pyqtSlot()
    def run(self) -> None:
        """执行当前任务并返回处理结果。"""
        host = None
        result: object = None
        error_message = ""
        try:
            host = CanBootHost(self.interface, self.channel, self.bitrate)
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
            elif self.operation == "flash":
                host.flash(self.firmware, self.key or str(DEFAULT_KEY_PATH),
                           lambda done, total: self.progress.emit(done, total))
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
                    "message": f"App切换完成，当前运行App {slot}",
                    "mode": "App", "slot": slot,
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
                    host.close()
                except Exception as exc:
                    if not error_message:
                        error_message = f"关闭CAN硬件失败：{exc}"
        if error_message:
            self.failed.emit(error_message)
        else:
            self.finished.emit(result)
