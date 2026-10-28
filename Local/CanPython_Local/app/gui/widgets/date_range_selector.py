"""紧凑的可弹出式时间范围选择控件。"""

from __future__ import annotations

from PyQt6.QtCore import QDate, QDateTime, QPoint, QTime, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDateTimeEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from app.gui.popovers import PopoverMessageBox as QMessageBox


class DateRangeSelector(QWidget):
    """平时只显示一行摘要，点击后弹出完整的起止时间选择面板。"""

    range_changed = pyqtSignal()

    def __init__(self) -> None:
        """初始化 DateRangeSelector，保存依赖并建立默认状态。"""
        super().__init__()
        self._enabled = True
        self._tracks_now = True
        self._start = QDateTime.currentDateTime()
        self._end = QDateTime.currentDateTime()
        self._changing_popup = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.button = QPushButton()
        self.button.setObjectName("dateRangeButton")
        self.button.setMinimumWidth(350)
        self.button.setToolTip("点击选择日志查询的时间跨度")
        self.button.clicked.connect(self._show_popup)
        layout.addWidget(self.button)

        self._popup = QFrame(self, Qt.WindowType.Popup)
        self._popup.setObjectName("dateRangePopup")
        self._popup.setMinimumWidth(510)
        popup_layout = QVBoxLayout(self._popup)
        popup_layout.setContentsMargins(12, 12, 12, 12)
        popup_layout.setSpacing(10)

        editors = QGridLayout()
        editors.addWidget(QLabel("起始时间"), 0, 0)
        editors.addWidget(QLabel("结束时间"), 0, 2)
        self.start_editor = QDateTimeEdit()
        self.end_editor = QDateTimeEdit()
        for editor in (self.start_editor, self.end_editor):
            editor.setCalendarPopup(True)
            editor.setDisplayFormat("yyyy-MM-dd HH:mm")
        editors.addWidget(self.start_editor, 1, 0)
        editors.addWidget(QLabel("~"), 1, 1, alignment=Qt.AlignmentFlag.AlignCenter)
        editors.addWidget(self.end_editor, 1, 2)
        editors.setColumnStretch(0, 1)
        editors.setColumnStretch(2, 1)
        popup_layout.addLayout(editors)

        quick_layout = QHBoxLayout()
        for caption, action in (
            ("今天", self._choose_today),
            ("7天", self._choose_last_7_days),
            ("本周", self._choose_this_week),
            ("30天", self._choose_last_30_days),
            ("本月", self._choose_this_month),
            ("全部", self._choose_all),
        ):
            button = QPushButton(caption)
            button.clicked.connect(action)
            quick_layout.addWidget(button)
        popup_layout.addLayout(quick_layout)

        confirm_layout = QHBoxLayout()
        confirm_layout.addStretch(1)
        confirm = QPushButton("确认")
        confirm.setObjectName("primaryButton")
        confirm.clicked.connect(self._apply_popup)
        confirm_layout.addWidget(confirm)
        popup_layout.addLayout(confirm_layout)

        self.start_editor.dateTimeChanged.connect(self._manual_time_changed)
        self.end_editor.dateTimeChanged.connect(self._manual_time_changed)
        self.reset(emit_signal=False)

    @staticmethod
    def _start_of_day(date: QDate) -> QDateTime:
        """创建或保存start of day相关数据或处理结果。"""
        return QDateTime(date, QTime(0, 0, 0))

    def reset(self, emit_signal: bool = True) -> None:
        """恢复今天00:00至当前时刻，并让结束时间随当前时间滚动。"""
        now = QDateTime.currentDateTime()
        self._enabled = True
        self._tracks_now = True
        self._start = self._start_of_day(now.date())
        self._end = now
        self._update_button_text()
        if emit_signal:
            self.range_changed.emit()

    def epoch_range(self) -> tuple[int | None, int | None]:
        """返回查询使用的毫秒时间戳；“全部”模式返回两个None。"""
        if not self._enabled:
            return None, None
        if self._tracks_now:
            self._end = QDateTime.currentDateTime()
            self._update_button_text()
        return self._start.toMSecsSinceEpoch(), self._end.toMSecsSinceEpoch()

    def _update_button_text(self) -> None:
        """更新update button text相关数据或处理结果。"""
        if not self._enabled:
            self.button.setText("  全部时间")
            return
        start = self._start.toString("yyyy-MM-dd HH:mm")
        end = self._end.toString("yyyy-MM-dd HH:mm")
        self.button.setText(f"  {start} ~ {end}")

    def _show_popup(self) -> None:
        """在摘要按钮正下方显示选择面板，不长期占用表格空间。"""
        self._changing_popup = True
        self.start_editor.setDateTime(self._start)
        self.end_editor.setDateTime(
            QDateTime.currentDateTime() if self._tracks_now else self._end
        )
        self._staged_enabled = self._enabled
        self._staged_tracks_now = self._tracks_now
        self._set_editors_enabled(self._staged_enabled)
        self._changing_popup = False
        position = self.button.mapToGlobal(QPoint(0, self.button.height() + 3))
        self._popup.move(position)
        self._popup.show()
        self._popup.raise_()

    def _set_editors_enabled(self, enabled: bool) -> None:
        """更新set editors enabled相关数据或处理结果。"""
        self.start_editor.setEnabled(enabled)
        self.end_editor.setEnabled(enabled)

    def _set_staged_range(self, start: QDateTime, end: QDateTime) -> None:
        """更新set staged range相关数据或处理结果。"""
        self._changing_popup = True
        self._staged_enabled = True
        self._staged_tracks_now = True
        self.start_editor.setDateTime(start)
        self.end_editor.setDateTime(end)
        self._set_editors_enabled(True)
        self._changing_popup = False

    def _manual_time_changed(self) -> None:
        """执行manual time changed内部辅助逻辑。"""
        if not self._changing_popup:
            self._staged_enabled = True
            self._staged_tracks_now = False
            self._set_editors_enabled(True)

    def _choose_today(self) -> None:
        """执行choose today内部辅助逻辑。"""
        now = QDateTime.currentDateTime()
        self._set_staged_range(self._start_of_day(now.date()), now)

    def _choose_last_7_days(self) -> None:
        """执行choose last 7 days内部辅助逻辑。"""
        now = QDateTime.currentDateTime()
        self._set_staged_range(self._start_of_day(now.date().addDays(-6)), now)

    def _choose_this_week(self) -> None:
        """执行choose this week内部辅助逻辑。"""
        now = QDateTime.currentDateTime()
        monday = now.date().addDays(1 - now.date().dayOfWeek())
        self._set_staged_range(self._start_of_day(monday), now)

    def _choose_last_30_days(self) -> None:
        """执行choose last 30 days内部辅助逻辑。"""
        now = QDateTime.currentDateTime()
        self._set_staged_range(self._start_of_day(now.date().addDays(-29)), now)

    def _choose_this_month(self) -> None:
        """执行choose this month内部辅助逻辑。"""
        now = QDateTime.currentDateTime()
        first_day = QDate(now.date().year(), now.date().month(), 1)
        self._set_staged_range(self._start_of_day(first_day), now)

    def _choose_all(self) -> None:
        """执行choose all内部辅助逻辑。"""
        self._staged_enabled = False
        self._staged_tracks_now = False
        self._set_editors_enabled(False)

    def _apply_popup(self) -> None:
        """创建或保存apply popup相关数据或处理结果。"""
        if (
            self._staged_enabled
            and self.start_editor.dateTime() > self.end_editor.dateTime()
        ):
            QMessageBox.warning(self._popup, "时间范围", "起始时间不能晚于结束时间")
            return
        self._enabled = self._staged_enabled
        self._tracks_now = self._staged_tracks_now
        if self._enabled:
            self._start = self.start_editor.dateTime()
            self._end = self.end_editor.dateTime()
        self._update_button_text()
        self._popup.close()
        self.range_changed.emit()
