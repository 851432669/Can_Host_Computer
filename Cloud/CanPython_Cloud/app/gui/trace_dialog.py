"""任务详情与异步导出界面；不改变使用日志原有七列及分页。"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QPlainTextEdit, QPushButton, QFileDialog
from app.gui.popovers import PopoverMessageBox as QMessageBox
from ..storage.trace_reader import task_detail
from ..storage.trace_export import export_asc
from ..storage.secure_db import connect_database

class ExportThread(QThread):
    """导出后台线程独立打开只读连接，不跨线程共享GUI的SQLite对象。"""
    done = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, store, task_id, path, parent):
        """只复制不可变路径、身份和密钥上下文，不复制连接。"""
        super().__init__(parent)
        self.path, self.scope, self.task_id, self.target = store.path, store.scope, task_id, path

    def run(self):
        """逐块校验解密并导出；异常只影响此次导出，不改变原始轨迹。"""
        db = None
        try:
            db = connect_database(self.path, self.scope.key, readonly=True)
            export_asc(SimpleNamespace(path=self.path, scope=self.scope, connection=db), self.task_id, self.target)
            self.done.emit(self.target)
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            if db is not None:
                db.close()

class TraceDialog(QDialog):
    """双击/右键日志打开；只有本账号仓库才能读取，旧记录只提示没有轨迹。"""
    def __init__(self, store, task_id, parent=None):
        """展示摘要、步骤与完整性；没有轨迹的旧任务不能伪造ASC。"""
        super().__init__(parent)
        self.store, self.task_id, self.thread = store, task_id, None
        self.setWindowTitle("烧录任务详情")
        self.setWindowIcon(parent.windowIcon() if parent else self.windowIcon())
        self.resize(760, 520)
        layout = QVBoxLayout(self)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.button = QPushButton("导出CAN报文（ASC）")
        layout.addWidget(self.text)
        self.frames_button = QPushButton("查看CAN报文")
        layout.addWidget(self.frames_button)
        layout.addWidget(self.button)
        try:
            task = task_detail(store, task_id)
            when = datetime.fromtimestamp(task["started_at"], timezone(timedelta(hours=8)))
            lines = [f"账号：{task['username']}    时间：{when:%Y/%m/%d %H:%M:%S}",
                     f"结果：{ {'SUCCESS':'成功','FAILED':'失败','INTERRUPTED':'中断'}.get(task['result'],task['result'])}",
                     f"CAN报文：{task['frame_count']}条    轨迹：{'完整' if task['complete'] else '不完整'}",
                     f"实际尝试耗时：{task['actual_seconds'] or 0:.3f}秒",
                     f"失败步骤：{task['failure_step'] or '--'}",
                     f"失败原因：{task['failure_reason'] or '--'}",
                     f"采集异常：{task['capture_error'] or '--'}", "", "执行步骤："]
            lines.extend(f"{s['elapsed_us']/1e6:.3f}s  {s['name']}  {s['detail']}" for s in task["steps"])
            self.text.setPlainText("\n".join(lines))
            self.button.clicked.connect(self.export)
            self.frames_button.clicked.connect(self.show_frames)
        except (ValueError, PermissionError) as exc:
            self.text.setPlainText(str(exc))
            self.button.setEnabled(False)
            self.frames_button.setEnabled(False)

    def show_frames(self):
        """按需打开分页报文视图，不增加使用日志主表列数或持续刷新负载。"""
        from .trace_frames_dialog import TraceFramesDialog
        TraceFramesDialog(self.store,self.task_id,self).exec()

    def export(self):
        """明确提示导出是明文，再由用户选择路径；不要求暴露数据库密钥。"""
        if QMessageBox.question(self, "导出CAN报文", "导出的ASC报文文件为明文，请妥善保管。是否继续？") != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, "另存CAN报文", "烧录记录_" + self.task_id + ".asc", "CAN报文 (*.asc)")
        if not path:
            return
        self.button.setEnabled(False)
        self.thread = ExportThread(self.store, self.task_id, path, self)
        self.thread.done.connect(lambda value: QMessageBox.information(self, "导出完成", value))
        self.thread.error.connect(lambda value: QMessageBox.warning(self, "导出失败", value))
        self.thread.finished.connect(lambda: self.button.setEnabled(True))
        self.thread.start()

    def closeEvent(self, event):
        """后台读取未结束时暂不销毁窗口，避免QThread运行中被释放。"""
        if self.thread is not None and self.thread.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)
