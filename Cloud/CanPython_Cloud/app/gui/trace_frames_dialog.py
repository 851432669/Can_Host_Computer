"""本机CAN轨迹分页查看；每次只解密所需块，不加载整个ASC或全部历史数据。"""
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QPushButton, QLabel, QHeaderView
from app.gui.popovers import PopoverMessageBox as QMessageBox
from ..storage.trace_reader import page_frames

class TraceFramesDialog(QDialog):
    """任务详情调用；显示采集到的帧而非自动重放，数据只在内存解密。"""
    def __init__(self, store, task_id, parent=None):
        """保存当前账号仓库引用，按每页200条显示时间/方向/ID/DLC/原始数据。"""
        super().__init__(parent)
        self.store, self.task_id, self.page = store, task_id, 1
        self.setWindowTitle("CAN报文（仅本工具采集）")
        if parent:
            self.setWindowIcon(parent.windowIcon())
        self.resize(850,520)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0,6)
        self.table.setHorizontalHeaderLabels(["相对时间(s)","方向","CAN ID","类型","DLC","数据"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(5,QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        controls = QHBoxLayout()
        self.previous = QPushButton("上一页")
        self.next = QPushButton("下一页")
        self.label = QLabel()
        controls.addWidget(self.previous)
        controls.addWidget(self.label)
        controls.addStretch()
        controls.addWidget(self.next)
        layout.addLayout(controls)
        self.previous.clicked.connect(lambda:self.load(self.page-1))
        self.next.clicked.connect(lambda:self.load(self.page+1))
        self.load(1)

    def load(self, page):
        """底层先做归属、摘要和认证校验；任一失败都不显示未经验证的报文。"""
        try:
            result = page_frames(self.store,self.task_id,page)
            self.page = result["page"]
            self.table.setRowCount(len(result["rows"]))
            for number,(elapsed,identifier,flags,data,dlc) in enumerate(result["rows"]):
                kind = "错误帧" if flags&4 else "远程帧" if flags&8 else "扩展" if flags&2 else "标准"
                if flags&16:
                    kind += " FD"
                for column,value in enumerate((f"{elapsed/1e6:.6f}","Tx" if flags&1 else "Rx",
                                                f"0x{identifier:X}",kind,str(dlc),data.hex(" ").upper())):
                    self.table.setItem(number,column,QTableWidgetItem(value))
            self.label.setText(f"第{self.page}/{result['pages']}页，共{result['total']}帧；"
                               + ("完整" if result["complete"] else "轨迹不完整"))
            self.previous.setEnabled(self.page>1)
            self.next.setEnabled(self.page<result["pages"])
        except Exception as exc:
            self.table.setRowCount(0)
            self.previous.setEnabled(False)
            self.next.setEnabled(False)
            QMessageBox.warning(self,"读取轨迹失败",str(exc))
