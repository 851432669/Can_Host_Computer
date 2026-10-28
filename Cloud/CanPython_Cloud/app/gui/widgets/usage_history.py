"""使用日志筛选、分页和表格展示控件。"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .date_range_selector import DateRangeSelector


# 存储层查询由主窗口注入，历史控件只负责组织筛选条件和展示结果。
HistoryQuery = Callable[[int | None, int | None, str, int, int], dict[str, object]]


class UsageHistoryWidget(QWidget):
    """提供时间/硬件ID搜索、每页20条分页和历史表格展示。"""

    PAGE_SIZE = 20
    record_requested = pyqtSignal(str)

    def __init__(self, query_history: HistoryQuery) -> None:
        """初始化 UsageHistoryWidget，保存依赖并建立默认状态。"""
        super().__init__()
        self._query_history = query_history
        self._current_page = 1
        self._total_pages = 1

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)

        filters = QHBoxLayout()
        self.date_range = DateRangeSelector()
        self.hardware_id = QLineEdit()
        self.hardware_id.setClearButtonEnabled(True)
        self.hardware_id.setPlaceholderText("输入完整或部分设备UID")
        self.search_button = QPushButton("搜索")
        self.reset_button = QPushButton("重置")

        filters.addWidget(self.date_range)
        filters.addWidget(self.hardware_id, 1)
        filters.addWidget(self.reset_button)
        filters.addWidget(self.search_button)
        layout.addLayout(filters)

        self.history = QTableWidget(0, 7)
        self.history.setHorizontalHeaderLabels(
            ["时间", "设备名", "设备UID", "CAN适配器", "烧录APP", "结果", "耗时(s)"]
        )
        self.history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history.setAlternatingRowColors(True)
        self.history.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history.customContextMenuRequested.connect(self._record_menu)
        self.history.cellDoubleClicked.connect(self._open_record)
        self.history.verticalHeader().setVisible(False)
        header = self.history.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.history, 1)

        pager = QHBoxLayout()
        self.record_count = QLabel("共0条")
        self.previous_button = QPushButton("上一页")
        self.page_label = QLabel("第 1 / 1 页")
        self.next_button = QPushButton("下一页")
        pager.addWidget(self.record_count)
        pager.addStretch(1)
        pager.addWidget(self.previous_button)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next_button)
        layout.addLayout(pager)

        self.search_button.clicked.connect(lambda: self.refresh(reset_page=True))
        self.reset_button.clicked.connect(self.reset_filters)
        self.date_range.range_changed.connect(lambda: self.refresh(reset_page=True))
        self.hardware_id.returnPressed.connect(lambda: self.refresh(reset_page=True))
        self.previous_button.clicked.connect(self._previous_page)
        self.next_button.clicked.connect(self._next_page)
        self.reset_filters(refresh=False)

    def reset_filters(self, refresh: bool = True) -> None:
        """恢复“今天”时间范围并清空硬件ID。"""
        self.hardware_id.clear()
        self.date_range.reset(emit_signal=False)
        if refresh:
            self.refresh(reset_page=True)

    def refresh(self, reset_page: bool = False) -> None:
        """按当前筛选条件读取一页数据；翻页始终保持相同筛选条件。"""
        if reset_page:
            self._current_page = 1
        start_ms, end_ms = self.date_range.epoch_range()
        result = self._query_history(
            start_ms,
            end_ms,
            self.hardware_id.text().strip(),
            self._current_page,
            self.PAGE_SIZE,
        )
        self._current_page = int(result.get("page", 1))
        self._total_pages = max(1, int(result.get("total_pages", 1)))
        self.set_history(result.get("rows", []))
        total = int(result.get("total", 0))
        self.record_count.setText(f"共{total}条，每页{self.PAGE_SIZE}条")
        self.page_label.setText(f"第 {self._current_page} / {self._total_pages} 页")
        self.previous_button.setEnabled(self._current_page > 1)
        self.next_button.setEnabled(self._current_page < self._total_pages)

    def set_history(self, rows: Iterable[dict[str, object]]) -> None:
        """用存储层返回的稳定字典接口刷新表格。"""
        values = list(rows)
        self.history.setRowCount(len(values))
        for row_index, row in enumerate(values):
            columns = (
                row.get("time", ""), row.get("device_name", ""), row.get("hardware_id", ""),
                row.get("adapter", ""), row.get("firmware", ""),
                row.get("result", ""), row.get("duration_seconds", ""),
            )
            for column_index, value in enumerate(columns):
                item = QTableWidgetItem(str(value))
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row.get("upgrade_id", ""))
                item.setToolTip(str(value))  # 窗口较小时也能查看完整UID及固件名称。
                if column_index in (5, 6):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.history.setItem(row_index, column_index, item)

    def _open_record(self, row, _column=0):
        """双击历史记录发出任务ID；权限和加密读取交给上层，不在控件中访问数据库。"""
        item = self.history.item(row, 0)
        task_id = item.data(Qt.ItemDataRole.UserRole) if item else ""
        if task_id:
            self.record_requested.emit(str(task_id))

    def _record_menu(self, position):
        """保留原表格布局，通过右键提供详情/导出入口。"""
        row = self.history.rowAt(position.y())
        if row < 0:
            return
        menu = QMenu(self)
        menu.addAction("查看详情 / 导出CAN报文（ASC）", lambda: self._open_record(row))
        menu.exec(self.history.viewport().mapToGlobal(position))

    def _previous_page(self) -> None:
        """执行previous page内部辅助逻辑。"""
        if self._current_page > 1:
            self._current_page -= 1
            self.refresh()

    def _next_page(self) -> None:
        """执行next page内部辅助逻辑。"""
        if self._current_page < self._total_pages:
            self._current_page += 1
            self.refresh()
