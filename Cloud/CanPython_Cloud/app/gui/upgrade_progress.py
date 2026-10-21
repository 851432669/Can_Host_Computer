"""升级进度显示层：主窗口调用，不参与 CAN 协议或 Flash 控制。"""
from __future__ import annotations
import time

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import QLabel, QProgressBar


class UpgradeProgressView(QObject):
    """共用烧录与回滚进度条，只有最终成功才能显示 100%。"""

    def __init__(self, label: QLabel, bar: QProgressBar) -> None:
        """接收固件页面控件；保存传输计数，供主窗口完成回调更新显示。"""
        super().__init__(bar)
        self.label = label
        self.bar = bar
        self._transfer = (0, 0)
        self._rollback_started_at: float | None = None
        self._rollback_timer = QTimer(self)
        self._rollback_timer.setInterval(100)
        self._rollback_timer.timeout.connect(self._advance_rollback)

    def begin(self, operation: str) -> None:
        """主窗口实际启动任务时调用，清除上次进度并开始单向百分比显示。"""
        self.stop()
        if operation == "flash":
            self._transfer = (0, 0)
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.label.setText("烧录进度：正在准备固件")
        elif operation == "rollback":
            # Boot 未上报逐页进度：百分比为等待进度估算，最终完成由真实应答确认。
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.label.setText("回滚进度：正在回滚并等待 App 确认")
            self._rollback_started_at = time.monotonic()
            self._rollback_timer.start()

    def _advance_rollback(self) -> None:
        """GUI 定时器按单调时钟推进估算；同一次操作不倒退，确认之前最多 99%。"""
        if self._rollback_started_at is None:
            return
        elapsed = max(0.0, time.monotonic() - self._rollback_started_at)
        # 常见交换与 App 试运行约需数秒，先用六秒推进到 90%，之后放缓等待确认。
        estimated = int(elapsed * 15) if elapsed <= 6 else 90 + int(elapsed - 6)
        percent = max(self.bar.value(), min(99, estimated))
        self.bar.setValue(percent)
        if percent == 99:
            self.label.setText("回滚进度：等待设备完成确认")

    def stop(self) -> None:
        """成功、失败、新任务及窗口关闭时调用，防止旧定时回调修改最终进度。"""
        self._rollback_timer.stop()
        self._rollback_started_at = None

    @staticmethod
    def _transfer_text(done: int, total: int) -> str:
        """按实际字节数计算 CAN 包与断点块；最后不足 1 KB 的块也计入。"""
        packets = (total + 3) // 4
        packet = (done + 3) // 4
        chunks = (total + 1023) // 1024
        committed = chunks if done == total else min(done // 1024, chunks)
        return (f"断点块：{committed}/{chunks}（1KB/块）；"
                f"分包：{packet}/{packets}包（{done}/{total}字节）")

    def update_transfer(self, done: int, total: int) -> None:
        """后台线程传入真实传输进度；全部传完仍需等待完整校验和启动确认。"""
        if total <= 0:
            return
        done = max(0, min(done, total))
        self._transfer = (done, total)
        text = self._transfer_text(done, total)
        if done == total:
            text += "；数据已传完，正在校验、交换并等待 App 确认"
        self.label.setText(text)
        self.bar.setRange(0, 100)
        self.bar.setValue(min(99, done * 100 // total))

    def succeed(self, operation: str) -> None:
        """成功日志写入后由主窗口调用，停止估算并显示最终完成状态。"""
        if operation not in ("flash", "rollback"):
            return
        self.stop()
        self.bar.setRange(0, 100)
        if operation == "flash":
            done, total = self._transfer
            self.label.setText(
                self._transfer_text(done, total) + "；烧录成功"
                if total else "烧录进度：烧录成功"
            )
        else:
            self.label.setText("回滚进度：完成，上一版本已确认运行")
        self.bar.setValue(100)

    def fail(self, operation: str) -> None:
        """失败时冻结当前百分比，具体原因由故障提示层说明。"""
        if operation == "rollback":
            self.stop()
            self.bar.setRange(0, 100)
            self.label.setText("回滚进度：未确认成功，请查看故障说明")
        elif operation == "flash":
            self.label.setText(self.label.text() + "；未确认烧录成功")
