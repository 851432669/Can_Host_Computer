"""通用只读分页表；主列表和会话事件复用同一控件，不向数据库写入。"""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, )
from app.gui.popovers import PopoverMessageBox as QMessageBox
from .formatting import label, display_value

class TablePanel(QWidget):
    """每页50条，保留所有字段；双击交给上层打开关联详情。"""
    record_requested = pyqtSignal(str, object)

    def __init__(self, reader, table, parent=None, fixed=None):
        """窗口注入只读仓库和受控筛选；不依赖账号服务或CAN驱动。"""
        super().__init__(parent)
        self.reader, self.table_name, self.fixed = reader, table, fixed
        self.page, self.items = 1, []
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.keyword = QLineEdit()
        self.keyword.setPlaceholderText("搜索当前表全部字段：账号 / UID / 文件名 / 错误原因…")
        search, refresh = QPushButton("搜索"), QPushButton("刷新")
        controls.addWidget(self.keyword, 1)
        controls.addWidget(search)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        layout.addWidget(self.table)
        pager = QHBoxLayout()
        self.previous, self.next, self.status = QPushButton("上一页"), QPushButton("下一页"), QLabel()
        pager.addWidget(self.previous)
        pager.addWidget(self.status, 1)
        pager.addWidget(self.next)
        layout.addLayout(pager)
        search.clicked.connect(lambda: self.load(1))
        self.keyword.returnPressed.connect(lambda: self.load(1))
        refresh.clicked.connect(lambda: self.load(self.page))
        self.previous.clicked.connect(lambda: self.load(self.page-1))
        self.next.clicked.connect(lambda: self.load(self.page+1))
        self.table.cellDoubleClicked.connect(self.open_selected)
        self.load(1)

    def load(self, page):
        """按需查询，不一次性加载整个库；刷新不会把RUNNING记录改成中断。"""
        try:
            result = self.reader.rows(self.table_name, page, self.keyword.text(), self.fixed)
            self.page, self.items = result["page"], result["rows"]
            # 先显示时间、账号、文件和结果，内部UUID等字段仍保留在右侧可横向查看。
            preferred = ("started_at_bjt", "connected_at_bjt", "occurred_at_bjt", "started_at",
                         "operator_username", "username", "operation", "device_name", "stm32_uid",
                         "firmware_file_name", "result", "duration_seconds", "actual_seconds",
                         "interface_name", "channel", "bitrate", "frame_count", "firmware_file_size")
            columns = [c for c in preferred if c in result["columns"]]
            columns += [c for c in result["columns"] if c not in columns]
            self.table.setColumnCount(len(columns))
            self.table.setHorizontalHeaderLabels([label(c) for c in columns])
            self.table.setRowCount(len(self.items))
            for number, row in enumerate(self.items):
                for column, field in enumerate(columns):
                    item = QTableWidgetItem(display_value(field, row[field], row))
                    item.setToolTip(field + "\n" + str(row[field]))
                    self.table.setItem(number, column, item)
            self.table.resizeColumnsToContents()
            for column in range(len(columns)):
                self.table.setColumnWidth(column, min(280, max(100, self.table.columnWidth(column))))
            self.status.setText(f"第 {self.page} / {result['pages']} 页，共 {result['total']} 条，每页50条；双击查看详情")
            self.previous.setEnabled(self.page > 1)
            self.next.setEnabled(self.page < result["pages"])
        except Exception as exc:
            self.table.setRowCount(0)
            self.items = []
            QMessageBox.warning(self, "读取失败", str(exc))

    def open_selected(self, row, _column=0):
        """只把当前页对应的完整行交给上层，翻页后不会误用旧行编号。"""
        if 0 <= row < len(self.items):
            self.record_requested.emit(self.table_name, self.items[row])
