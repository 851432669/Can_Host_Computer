"""统一管理员窗口：日志页只读，签发页延迟初始化并单独管理私钥。"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMainWindow, QTabWidget, QWidget
from app.gui.popovers import PopoverMessageBox as QMessageBox
from app.software_version import software_title
from viewer.window import ViewerWindow


class AdminManagerWindow(QMainWindow):
    """发行自检不加载任何管理员私钥、账号数据库或真实日志。"""
    def __init__(self, *, startup_check=False):
        super().__init__()
        self.setWindowTitle(software_title("CAN管理员工具 · 授权签发与日志解析"))
        self.resize(1280, 800)
        self.signer = None
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.viewer = ViewerWindow(startup_check=startup_check)
        self.viewer.setWindowFlags(Qt.WindowType.Widget)
        self.tabs.addTab(self.viewer, "CAN日志解析")
        self.tabs.addTab(QWidget(), "账号授权签发")
        self.tabs.currentChanged.connect(self._activate)

    def _activate(self, index):
        """用户首次打开签发页才连接原签发库，初始化失败可再次尝试。"""
        if index != 1 or self.signer is not None:
            return
        try:
            from .window import AdminWindow
            signer = AdminWindow()
        except Exception as exc:
            QMessageBox.warning(self, "签发页无法打开", str(exc))
            self.tabs.setCurrentIndex(0)
            return
        self.signer = signer
        signer.setWindowFlags(Qt.WindowType.Widget)
        self.tabs.blockSignals(True)
        placeholder = self.tabs.widget(1)
        self.tabs.removeTab(1)
        self.tabs.addTab(signer, "账号授权签发")
        self.tabs.setCurrentIndex(1)
        self.tabs.blockSignals(False)
        placeholder.deleteLater()

    def closeEvent(self, event):
        """导出任务未结束时保持整个窗口，避免销毁仍运行的线程。"""
        if not self.viewer.close():
            event.ignore()
            return
        if self.signer:
            self.signer.close()
        super().closeEvent(event)
