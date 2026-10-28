"""设备诊断页面控制接口：复用主窗口任务调度，Local/Cloud行为保持一致。"""
from datetime import datetime, timedelta, timezone
from app.gui.popovers import PopoverMessageBox as QMessageBox


class DiagnosticsController:
    """主窗口混入接口；不创建第二套CAN线程，防止诊断和烧录竞争。"""

    def request_diagnostics(self, group: str) -> None:
        """校验模式和互斥状态；EEPROM写验必须得到用户明确确认。"""
        if not self._connected:
            self.diagnostics_page.hint.setText("请先连接CAN")
            return
        if not self._current_mode.startswith("App 模式"):
            self.diagnostics_page.hint.setText("请先运行App，再查询模块信息")
            return
        if (self._operation_running and self._operation_name != "probe") or self._pending_operation:
            self.diagnostics_page.hint.setText("CAN正在执行操作，请完成后再查询")
            return
        if group == "test":
            answer = QMessageBox.question(
                self, "确认EEPROM写入验证",
                "将写入并校验EEPROM最后128字节（0xFF80～0xFFFF）。\n"
                "该区域内容会被覆盖，不影响本项目参数区。确定继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.start_operation("diagnostics_" + group)

    def _diagnostics_availability(self) -> None:
        """按真实任务状态更新入口；状态轮询期间允许点击并走原队列。"""
        if not hasattr(self, "diagnostics_page"):
            return
        busy = self._operation_running and self._operation_name != "probe"
        available = self._connected and self._current_mode.startswith("App 模式") and not busy
        hint = ("正在执行CAN操作，请稍候" if busy else
                "点击刷新读取模块状态" if available else
                "请连接CAN并运行支持诊断的App")
        changed = available != getattr(self.diagnostics_page, "_available", False)
        self.diagnostics_page.set_available(available, hint if changed or not available else "")

    def _diagnostics_begin(self, operation: str) -> None:
        """实际启动时清除本次查询模块的旧结果，防止旧数据被误读。"""
        group = operation.removeprefix("diagnostics_")
        groups = None if group == "all" else ("eeprom",) if group == "test" else (group,)
        self.diagnostics_page.invalidate(groups, "正在查询…")

    def _diagnostics_result(self, result: dict) -> None:
        """工作线程返回后仅更新诊断页，不写烧录日志或云烧录记录。"""
        if not self._connected or self._disconnect_requested:
            return
        stamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
        self.diagnostics_page.show_snapshot(result, stamp)
        if result.get("simulated"):
            self.diagnostics_page.hint.setText("Virtual CAN 模拟数据，仅用于界面及查询流程测试")

    def _diagnostics_error(self, message: str) -> None:
        """诊断失败展示可读原因，不弹出命令码错误框。"""
        self.diagnostics_page.hint.setText(message)

