"""独立日志查看器主窗口：只管理账号库选择、分页视图和导出入口。"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QComboBox,
    QPushButton, QLabel, QFileDialog, )
from app.gui.popovers import PopoverMessageBox as QMessageBox
from .repository import AuditReader, TABLES, discover_databases
from .table_panel import TablePanel
from .detail_dialog import DetailDialog
from .jobs import ExportJob
from .key_controls import AdminKeyBar
from app.software_version import software_title

class ViewerWindow(QMainWindow):
    """不提供CAN操作、账号注册或云端上传；所有数据访问都是本机只读。"""

    def __init__(self, *, startup_check=False):
        """搭建紧凑外壳，数据表和详情分别在独立文件维护。"""
        super().__init__()
        self.reader, self.panel, self.job = None, None, None
        self.setWindowTitle(software_title("CAN加密日志查看器"))
        self.resize(1280, 780)
        self.setMinimumSize(980, 600)
        body = QWidget()
        self.setCentralWidget(body)
        self.layout = QVBoxLayout(body)
        self.key_bar = AdminKeyBar(self, autoload=not startup_check)
        self.admin_key = self.key_bar.private_key
        self.layout.addWidget(self.key_bar)
        top = QHBoxLayout()
        self.accounts = QComboBox()
        self.accounts.setMinimumContentsLength(35)
        self.accounts.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        scan, open_file = QPushButton("扫描本机日志"), QPushButton("选择数据库…")
        self.open_button = QPushButton("打开所选日志")
        top.addWidget(self.accounts, 1)
        for widget in (scan, self.open_button, open_file):
            top.addWidget(widget)
        self.layout.addLayout(top)
        self.info = QLabel("管理员专用：本机日志用DPAPI解锁；其他用户日志需管理员私钥和key.admin.json。")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(self.info.textInteractionFlags() |
            Qt.TextInteractionFlag.TextSelectableByMouse)
        self.layout.addWidget(self.info)
        row = QHBoxLayout()
        self.tables = QComboBox()
        self.export_button = QPushButton("导出明文数据库副本…")
        self.export_button.setEnabled(False)
        row.addWidget(QLabel("数据表"))
        row.addWidget(self.tables, 1)
        row.addWidget(self.export_button)
        self.layout.addLayout(row)
        self.empty = QLabel("只在内存中解密；不会执行恢复、迁移、清理或修改历史记录。")
        self.layout.addWidget(self.empty, 1)
        scan.clicked.connect(self.scan)
        open_file.clicked.connect(self.choose)
        self.open_button.clicked.connect(self.open_selected)
        self.tables.currentIndexChanged.connect(self.change_table)
        self.export_button.clicked.connect(self.export_database)
        self.key_bar.key_changed.connect(self.admin_key_changed)
        if not startup_check:
            self.scan()
        self.statusBar().showMessage("就绪 · 导出副本/ASC报文为明文，请妥善保管")

    def scan(self):
        """扫描约定目录；仅打开小型只读连接读取账号名，损坏的库仍保留选择入口。"""
        self.accounts.clear()
        for path in discover_databases():
            try:
                probe = AuditReader(path, self.admin_key)
                try:
                    edition = "Cloud" if path.parent.parent.name == "cloud" else "Local"
                    name = edition + " · " + probe.username
                finally:
                    probe.close()
            except Exception:
                name = "无法解锁 · " + path.parent.name[:16]
            self.accounts.addItem(name, str(path))
            self.accounts.setItemData(self.accounts.count()-1, str(path), 3)
        self.open_button.setEnabled(self.accounts.count() > 0)

    def choose(self):
        """允许选择保留原账号目录结构的备份；不复制、不重命名、不自动迁移数据。"""
        path, _ = QFileDialog.getOpenFileName(self, "选择审计数据库", "", "数据库 (*.db *.sqlite *.sqlite3)")
        if path:
            self.open_path(path)

    def open_selected(self):
        """显式点击后才展示明细；不会自动混合不同账号的数据。"""
        if self.accounts.currentData():
            self.open_path(self.accounts.currentData())

    def open_path(self, path):
        """新库验证成功后才替换旧连接；失败保持当前视图，便于继续排查。"""
        if self.job is not None and self.job.isRunning():
            QMessageBox.information(self, "正在导出", "请等待当前导出完成后再切换数据库。")
            return False
        try:
            candidate = AuditReader(path, self.admin_key)
        except Exception as exc:
            QMessageBox.warning(self, "无法打开日志", str(exc))
            return False
        if self.reader:
            self.reader.close()
        self.reader = candidate
        self.info.setText(f"账号：{candidate.username}  |  " +
            ("SQLCipher加密库 · " + candidate.unlock_mode + " · 只读" if candidate.scope else "旧版明文库 · 只读") +
            "\n" + str(candidate.path))
        self.tables.blockSignals(True)
        self.tables.clear()
        for table in candidate.tables:
            self.tables.addItem(TABLES[table][0], table)
        self.tables.blockSignals(False)
        self.export_button.setEnabled(True)
        self.change_table()
        return True

    def admin_key_changed(self, key):
        """只更新后续打开所用私钥，不改写当前数据库或把私钥写入客户端配置。"""
        self.admin_key = key
        self.scan()

    def change_table(self, *_):
        """复用分页控件展示全部字段；销毁旧视图，不保留另一个账号的数据副本。"""
        if not self.reader or not self.tables.currentData():
            return
        if self.panel:
            self.layout.removeWidget(self.panel)
            self.panel.deleteLater()
        self.empty.hide()
        self.panel = TablePanel(self.reader, self.tables.currentData(), self)
        self.panel.record_requested.connect(self.show_detail)
        self.layout.addWidget(self.panel, 1)

    def show_detail(self, table, row):
        """只读关联详情；非法或不完整数据以明确错误反馈，不写库纠正。"""
        try:
            DetailDialog(self.reader, table, row, self).exec()
        except Exception as exc:
            QMessageBox.warning(self, "详情读取失败", str(exc))

    def export_database(self):
        """警示敏感明文副本；不导出原始密钥，frames.enc仍需单独导出ASC。"""
        if QMessageBox.question(self, "明文导出确认",
                "将生成无需密码即可打开的SQLite副本，包含当前库所有账号/UID/日志字段。\n"
                "不会解密独立frames.enc文件。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存明文数据库副本", "audit_readable.db", "SQLite数据库 (*.db)")
        if not path:
            return
        self.export_button.setEnabled(False)
        self.job = ExportJob(self.reader, path, parent=self)
        self.job.done.connect(lambda p: self.statusBar().showMessage("导出完成：" + p))
        self.job.error.connect(lambda e: QMessageBox.warning(self, "导出失败", e))
        self.job.finished.connect(lambda: self.export_button.setEnabled(True))
        self.job.start()

    def closeEvent(self, event):
        """导出结束后才能关闭；源库仅释放连接，绝不删除或迁移任何数据。"""
        if self.job is not None and self.job.isRunning():
            self.statusBar().showMessage("正在导出，请等待完成后关闭。")
            event.ignore()
            return
        if self.reader:
            self.reader.close()
        super().closeEvent(event)
