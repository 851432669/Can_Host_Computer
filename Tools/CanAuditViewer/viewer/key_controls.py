"""管理员密钥加载/备份控件；只控制内部解密能力，不实施授权签发或联网认证。"""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton, QFileDialog, QInputDialog, QLineEdit, QMessageBox
from app.storage.audit_recovery import public_key_id
from .admin_keys import default_key_file, load_private_key, save_backup

class AdminKeyBar(QWidget):
    """管理员私钥独立保管；知道日志公钥或持有普通客户端不能解开其他电脑的封装。"""
    key_changed = pyqtSignal(object)

    def __init__(self, parent=None, *, autoload=True):
        """尝试加载管理员本机DPAPI文件，不在界面或配置文件中保存私钥明文。"""
        super().__init__(parent)
        self.private_key = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.status = QLabel("管理员密钥未加载：仍可查看本Windows用户日志")
        load, self.backup = QPushButton("加载管理员密钥…"), QPushButton("备份/配发管理密钥…")
        row.addWidget(self.status, 1)
        row.addWidget(load)
        row.addWidget(self.backup)
        self.backup.setEnabled(False)
        load.clicked.connect(self.load)
        self.backup.clicked.connect(self.export_backup)
        path = default_key_file() if autoload else None
        if path is not None and path.is_file():
            try:
                self.set_key(load_private_key(path))
            except Exception:
                self.status.setText("本机管理员密钥无法解锁，请使用原Windows用户或加载加密备份")

    def set_key(self, key):
        """只展示公钥指纹，通知主窗口清理旧账号视图，避免不同密钥上下文混淆。"""
        self.private_key = key
        self.status.setText("已加载管理员恢复密钥：" + public_key_id(key.public_key())[:16])
        self.backup.setEnabled(True)
        self.key_changed.emit(key)

    def load(self):
        """手动选择DPAPI私钥或密码加密PEM；密码只在本次调用中使用。"""
        path, _ = QFileDialog.getOpenFileName(self, "加载管理员恢复私钥", "",
                                            "管理员密钥 (*.dpapi *.pem)")
        if not path:
            return
        try:
            try:
                key = load_private_key(path)
            except TypeError:
                password, ok = QInputDialog.getText(self, "私钥备份密码",
                    "输入管理员提供的私钥备份密码：", QLineEdit.EchoMode.Password)
                if not ok:
                    return
                key = load_private_key(path, password.encode())
            self.set_key(key)
        except Exception as exc:
            QMessageBox.warning(self, "加载失败", "管理员私钥无法解锁：" + str(exc))

    def export_backup(self):
        """仅供管理员主动配发：先设置备份密码，再选择新文件，不覆盖原私钥。"""
        password, ok = QInputDialog.getText(self, "加密备份/配发",
            "设置私钥备份密码（不要与文件一起发送）：", QLineEdit.EchoMode.Password)
        if not ok:
            return
        confirmation, ok = QInputDialog.getText(self, "确认备份密码",
            "再次输入备份密码：", QLineEdit.EchoMode.Password)
        if not ok:
            return
        if not password or confirmation != password:
            QMessageBox.warning(self, "未导出", "密码不能为空，且两次输入需要一致。")
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存管理员私钥加密备份",
            "audit_admin.admin-key.pem", "密码加密私钥 (*.pem)")
        if path:
            try:
                save_backup(self.private_key, path, password.encode())
                QMessageBox.information(self, "备份完成", "仅将查看器和加密私钥配发给可信管理员，密码请另行传递。")
            except Exception as exc:
                QMessageBox.warning(self, "备份失败", str(exc))
