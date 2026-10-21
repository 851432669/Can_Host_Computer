"""CAN轨迹窗口：复用原有认证解密与分页接口，不加载上位机的CAN控制模块。"""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView,
)
from app.storage.trace_reader import page_frames

class FramesDialog(QDialog):
    """每页200帧，只在内存解密；没有发送或重放CAN报文的接口。"""

    def __init__(self, reader, task_id, parent=None):
        """详情窗口注入已解锁只读仓库，密钥不显示在任何输入框。"""
        super().__init__(parent)
        self.reader, self.task_id, self.page = reader, task_id, 1
        self.setWindowTitle("CAN报文 · 只读")
        if parent:
            self.setWindowIcon(parent.windowIcon())
        self.resize(1000, 600)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["相对时间(s)", "方向", "CAN ID", "帧类型", "DLC", "数据"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        bar = QHBoxLayout()
        self.previous, self.next, self.status = QPushButton("上一页"), QPushButton("下一页"), QLabel()
        for widget in (self.previous, self.status, self.next):
            bar.addWidget(widget)
        layout.addLayout(bar)
        self.previous.clicked.connect(lambda: self.load(self.page-1))
        self.next.clicked.connect(lambda: self.load(self.page+1))
        self.load(1)

    def load(self, page):
        """认证失败/缺文件时清空旧报文并显示具体原因，不继续显示未经校验的数据。"""
        self.table.setRowCount(0)
        try:
            result = page_frames(self.reader, self.task_id, page)
            self.page = result["page"]
            self.table.setRowCount(len(result["rows"]))
            for number, (elapsed, identifier, flags, payload, dlc) in enumerate(result["rows"]):
                kind = "错误" if flags&4 else "远程" if flags&8 else "扩展" if flags&2 else "标准"
                kind += (" FD" if flags&16 else "") + (" BRS" if flags&32 else "") + (" ESI" if flags&64 else "")
                values = (f"{elapsed/1e6:.6f}", "Tx" if flags&1 else "Rx",
                          f"0x{identifier:X}", kind, str(dlc), payload.hex(" ").upper())
                for column, value in enumerate(values):
                    self.table.setItem(number, column, QTableWidgetItem(value))
            self.status.setText(f"第{self.page}/{result['pages']}页，共{result['total']}帧；" +
                                ("完整" if result["complete"] else "采集不完整"))
            self.previous.setEnabled(self.page > 1)
            self.next.setEnabled(self.page < result["pages"])
        except Exception as exc:
            self.previous.setEnabled(False)
            self.next.setEnabled(False)
            self.status.setText("读取失败：" + str(exc))
