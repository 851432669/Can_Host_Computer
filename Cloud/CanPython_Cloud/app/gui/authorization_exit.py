"""授权失效的安全退场协调：立即阻止新任务，已有 CAN 任务先完成收尾。"""


class AuthorizationExitController:
    """主窗口混入；Cloud 心跳通知调用，Local 共用任务关闭保护与生命周期逻辑。"""

    def authorization_exit_pending(self):
        """任务创建入口查询；返回待退出标记，不触发网络或操作硬件。"""
        return bool(getattr(self, "_authorization_exit", None))

    def can_task_running(self):
        """closeEvent 查询真实 CAN 线程，避免 finished 信号与 QThread 退出之间的窗口。"""
        thread = getattr(self, "_active_can_thread", None)
        try:
            running = thread is not None and thread.isRunning()
        except RuntimeError:
            running = False  # Qt 已处理 deleteLater，底层线程对象已释放。
        return bool(self._operation_running or running)

    def defer_authorization_exit(self, message, callback):
        """服务器撤销后调用；不杀线程、不清除许可证，任务安全结束后再关闭账户窗口。"""
        self._authorization_exit = (message, callback)
        self._pending_operation = None
        self._requested_operations.clear()
        self._poll_timer.stop()
        self.connect_button.setEnabled(False)
        for button in (self.flash_button, self.jump_button, self.reset_button, self.rollback_button):
            button.setEnabled(False)
        if self.can_task_running():
            self.log.appendPlainText("授权已失效：禁止新任务，当前任务安全结束后退出登录。")
        else:
            self.finish_authorization_exit()

    def finish_authorization_exit(self):
        """CAN 线程 finished 后调用；仅执行一次应用层退出回调。"""
        pending = getattr(self, "_authorization_exit", None)
        if pending is None:
            return False
        self._authorization_exit = None
        message, callback = pending
        callback(self, message)
        return True
