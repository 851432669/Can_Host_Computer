"""关联详情窗口：摘要、完整字段、步骤和会话事件分开呈现，避免业务堆在主窗口。"""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QPlainTextEdit,
    QPushButton, QLabel, QFileDialog, )
from app.gui.popovers import PopoverMessageBox as QMessageBox
from .formatting import readable_summary, raw_json
from .table_panel import TablePanel
from .frames_dialog import FramesDialog
from .jobs import ExportJob

class DetailDialog(QDialog):
    """主表双击打开；只查看已有事实，没有旧轨迹时不生成伪造CAN报文。"""

    def __init__(self, reader, table, row, parent=None):
        """仓库负责关联查询；本层只组装中文界面和确认导出交互。"""
        super().__init__(parent)
        self.reader, self.job = reader, None
        self.setWindowTitle("完整日志详情 · 只读")
        if parent:
            self.setWindowIcon(parent.windowIcon())
        self.resize(1000, 700)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        data, self.task_id, session_id, warning = reader.details(table, row)
        self.data = data
        self.summary = self.add_text(tabs, "信息摘要", readable_summary(data, warning))
        self.add_text(tabs, "完整字段（原始值）", raw_json(data))
        if self.task_id and "完整任务" in data:
            steps = TablePanel(reader, "trace_steps", self, {"task_id": self.task_id})
            tabs.addTab(steps, "执行步骤")
        if session_id and "operation_events" in reader.tables:
            events = TablePanel(reader, "operation_events", self, {"session_id": session_id})
            tabs.addTab(events, "所属会话事件")
        layout.addWidget(tabs)
        self.status = QLabel(warning or "认证解密在内存完成；导出前不会创建明文文件。")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        bar = QHBoxLayout()
        self.frames = QPushButton("查看CAN报文")
        self.export = QPushButton("导出CAN报文（ASC）")
        allowed = bool(self.task_id and "完整任务" in data)
        has_frames = allowed and data["完整任务"]["frame_count"] > 0
        self.frames.setEnabled(has_frames)
        self.export.setEnabled(allowed)
        if allowed and not has_frames:
            self.status.setText("该任务未采集CAN报文；连接会话只记录连接/断开，不持续保存空闲轮询帧。")
        self.frames.clicked.connect(self.show_frames)
        self.export.clicked.connect(self.export_trace)
        bar.addStretch()
        bar.addWidget(self.frames)
        bar.addWidget(self.export)
        layout.addLayout(bar)

    @staticmethod
    def add_text(tabs, title, text):
        """全部描述使用纯文本控件，不执行历史数据中的HTML、链接或脚本。"""
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        tabs.addTab(view, title)
        return view

    def show_frames(self):
        """独立分页读取经过认证的CAN帧，绝不打开CAN适配器。"""
        FramesDialog(self.reader, self.task_id, self).exec()

    def export_trace(self):
        """用户明确确认后仅导出明文ASC报文，步骤及摘要仍在详情中查看。"""
        if QMessageBox.question(self, "明文导出确认",
                "导出的ASC报文文件为明文，请妥善保管。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存CAN报文",
            "trace_" + self.task_id + ".asc", "CAN报文 (*.asc)")
        if path:
            self.export.setEnabled(False)
            self.job = ExportJob(self.reader, path, self.task_id, self)
            self.job.done.connect(lambda p: self.status.setText("导出完成：" + p))
            self.job.error.connect(lambda e: QMessageBox.warning(self, "导出失败", e))
            self.job.finished.connect(lambda: self.export.setEnabled(True))
            self.job.start()

    def closeEvent(self, event):
        """导出未结束时保持窗口及线程存活，不强行中断正在校验的读取。"""
        if self.job is not None and self.job.isRunning():
            self.status.setText("正在导出，请等待完成后关闭。")
            event.ignore()
        else:
            super().closeEvent(event)
