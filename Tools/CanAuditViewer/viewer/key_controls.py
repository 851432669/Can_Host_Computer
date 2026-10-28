"""日志恢复凭据状态栏：OS自动加载，运行时不选择、生成或导出私钥文件。"""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton
from app.storage.audit_recovery import public_key_id
from admin_tool.auto_keys import load_recovery_key


class AdminKeyBar(QWidget):
    """凭据缺失时仍可查看本Windows用户日志，不创建替代密钥。"""
    key_changed = pyqtSignal(object)

    def __init__(self, parent=None, *, autoload=True):
        super().__init__(parent)
        self.private_key = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.status = QLabel("管理员凭据未加载：仍可查看本Windows用户日志")
        refresh = QPushButton("刷新管理员凭据")
        row.addWidget(self.status, 1)
        row.addWidget(refresh)
        refresh.clicked.connect(self.refresh)
        if autoload:
            self.refresh()

    def set_key(self, key):
        """只显示匹配公钥指纹，通知读取器后续使用新的内存密钥对象。"""
        self.private_key = key
        self.status.setText("管理员日志凭据已自动加载：" + public_key_id(key.public_key())[:16])
        self.key_changed.emit(key)

    def refresh(self):
        """只读当前Windows保管库，无文件选择和私钥导出入口。"""
        try:
            self.set_key(load_recovery_key())
        except (ValueError, OSError) as exc:
            self.private_key = None
            self.status.setText("管理员日志凭据未就绪：" + str(exc))
            self.key_changed.emit(None)
