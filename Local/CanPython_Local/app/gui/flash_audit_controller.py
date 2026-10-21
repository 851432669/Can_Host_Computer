"""每次烧写的审计接线；两版共用，不更新连接会话中的历史设备字段。"""
from pathlib import Path
from ..storage.flash_snapshot import FlashAuditRequest
from ..presentation.device_status import device_status_text
from .config import INTERFACES, bitrate_value


class FlashAuditController:
    """主窗口混入接口，准备上下文并接收已持久化的新任务编号。"""

    def _audit_mode_changed(self, mode):
        """空闲轮询仅记状态变化，不逐秒落盘重复CAN帧，控制长期运行的日志增长。"""
        if self._session_id:
            try:
                self._audit_store.add_event(self._session_id, "STATE_CHANGED",
                    {"before": self._current_mode, "after": mode})
            except Exception as exc:
                self.log.appendPlainText("状态变化日志保存失败：" + type(exc).__name__)

    def _trace_finished(self, payload):
        """所有采集动作共用收尾接口；采集故障与设备烧录结果分别报告，不伪造成功轨迹。"""
        error = payload.get("capture_error")
        if error:
            self.log.appendPlainText("详细轨迹不完整：" + error)
        hook = getattr(self, "_enqueue_cloud_trace", None)
        if hook is not None:
            hook(str(payload["task_id"]))

    def _show_trace_report(self, task_id):
        """上层只负责打开独立详情界面，业务表格和存储实现互不耦合。"""
        from .trace_dialog import TraceDialog
        dialog = TraceDialog(self._audit_store, task_id, self)
        dialog.exec()

    def _start_audit_upgrade(self) -> FlashAuditRequest:
        """真正启动线程前调用；无法保存记录时先停止，不允许无记录烧写。"""
        path = self._audit_store.path
        if self._session_id is None or str(path) == ":memory:":
            raise ValueError("本次尚未开始烧录：本机记录库不可用，请检查目录权限并重新连接CAN。")
        return FlashAuditRequest(
            Path(path), self._session_id, self._operator_username,
            self.interface.currentText(), INTERFACES[self.interface.currentText()],
            self.channel.currentText().strip(), bitrate_value(self.bitrate.currentText()),
            self._audit_store.scope.key if self._audit_store.scope else None,
            self._audit_store.scope.owner_id if self._audit_store.scope else "")

    def _flash_audit_started(self, payload: dict) -> None:
        """后台事务提交后在GUI线程调用；只关联本次新编号，UID用本次实测值刷新显示。"""
        self._active_upgrade_id = str(payload["upgrade_id"])
        self._current_mode = str(payload["mode"])
        self.mode_status.setText("当前状态：" + device_status_text(self._current_mode))
        if self._current_mode.startswith("App 模式"):
            self._clear_boot_countdown()
        self._refresh_device_identity(str(payload["mode"]), payload["device_info"])

