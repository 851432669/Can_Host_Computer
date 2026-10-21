"""设备诊断独立页面：只展示数据和发出操作意图，不接触CAN、串口和服务器。"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)
from ...domain.diagnostics import GROUP_TITLES, ROW_NAMES, rows_for


class DiagnosticsPage(QWidget):
    """三个模块卡片统一由刷新全部更新，查询不刷入烧录日志。"""

    def __init__(self, request):
        """主窗口注入请求接口；页面不自行创建线程或硬件句柄。"""
        super().__init__()
        self.fields = {}
        self.buttons = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        title = QLabel("设备诊断")
        title.setStyleSheet("font-size:22px;font-weight:600;")
        layout.addWidget(title)
        summary = QGroupBox("CAN与STM32状态")
        summary_layout = QVBoxLayout(summary)
        self.connection_status = QLabel("未连接")
        self.mode_status = QLabel("当前模式/App：未知")
        self.hardware_status = QLabel("STM32硬件信息：未知")
        for label in (self.connection_status, self.mode_status, self.hardware_status):
            label.setWordWrap(True)
            summary_layout.addWidget(label)
        layout.addWidget(summary)
        toolbar = QHBoxLayout()
        self.refresh_all = QPushButton("刷新全部")
        self.refresh_all.clicked.connect(lambda: request("all"))
        toolbar.addWidget(self.refresh_all)
        self.buttons.append(self.refresh_all)
        toolbar.addStretch()
        self.hint = QLabel("请连接CAN并运行支持诊断的App")
        self.hint.setWordWrap(True)
        toolbar.addWidget(self.hint, 1)
        layout.addLayout(toolbar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        cards = QVBoxLayout(content)
        cards.setContentsMargins(0, 0, 4, 0)
        for group, caption in GROUP_TITLES.items():
            box = QGroupBox(caption)
            box_layout = QVBoxLayout(box)
            stamp = QLabel("尚未查询")
            self.fields[(group, "_stamp")] = stamp
            # 改动：移除各模块刷新入口，统一查询一次快照，避免分组时间不一致。
            box_layout.addWidget(stamp)
            form = QFormLayout()
            form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
            for name in ROW_NAMES[group]:
                value = QLabel("--")
                value.setWordWrap(True)
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                form.addRow(name + "：", value)
                self.fields[(group, name)] = value
            box_layout.addLayout(form)
            if group == "eeprom":
                test = QPushButton("保留区写入验证")
                test.clicked.connect(lambda: request("test"))
                self.buttons.append(test)
                box_layout.addWidget(test)
            cards.addWidget(box)
        cards.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        note = QLabel(
            "STATUS为估算电压，门限需万用表实测验证；低电平不能单独证明模块关机。"
            "请使用12V正常供电。Boot、烧录、交换和回滚期间不查询模块。")
        note.setWordWrap(True)
        note.setStyleSheet("color:#68788b;")
        layout.addWidget(note)
        self.set_available(False)

    def set_available(self, available: bool, message: str = "") -> None:
        """主窗口按连接/任务状态启用按钮；不自行轮询，保留明确的操作提示。"""
        for button in self.buttons:
            button.setEnabled(available)
        self._available = available
        if message:
            self.hint.setText(message)

    def invalidate(self, groups=None, reason="尚未查询") -> None:
        """断开、重启、查询开始/失败时标记数据失效，旧值不冒充实时状态。"""
        for group in groups or GROUP_TITLES:
            self.fields[(group, "_stamp")].setText(reason)
            for name in ROW_NAMES[group]:
                self.fields[(group, name)].setText("--")

    def show_snapshot(self, result: dict, stamp: str) -> None:
        """主线程回调更新完整模块数据，时间统一由控制器按北京时间提供。"""
        for group in result["groups"]:
            for name, value in rows_for(group, result["values"]):
                self.fields[(group, name)].setText(value)
            self.fields[(group, "_stamp")].setText("最后查询：" + stamp)
        self.hint.setText("查询完成；页面数据为本次快照，点击刷新全部获取最新状态")

