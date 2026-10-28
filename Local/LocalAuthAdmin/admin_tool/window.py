"""授权签发页：只负责交互，校验、签名与文件提交委托独立模块。"""
import json
from pathlib import Path
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QFormLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QSpinBox, QComboBox, QPlainTextEdit, QFileDialog, )
from app.gui.popovers import PopoverMessageBox as QMessageBox
from issuance_store import IssuanceStore
from .files import save_authorization
from .issuer import build_document
from .auto_keys import load_signing_key
from .file_drop import FileDropArea
from .request_input import load_input, suggested_output

class AdminWindow(QMainWindow):
    """签发端仍使用原数据库路径；私钥只在明确签发时加载。"""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CAN账号授权签发")
        self.resize(760, 560)
        self._request = None
        self._source_authorization_id = None
        self._issuance_store = IssuanceStore()
        body = FileDropArea()
        body.file_dropped.connect(self.load_input_file)
        body.file_rejected.connect(self.reject_input)
        self.setCentralWidget(body)
        layout = QVBoxLayout(body)
        form = QFormLayout()
        self.key_status = QLabel("自动使用当前Windows凭据保管库中的签发密钥，无需选择文件。")
        self.key_status.setWordWrap(True)
        form.addRow("签发密钥", self.key_status)
        self.request_path = QLineEdit()
        self.request_path.setReadOnly(True)
        self.request_path.setAcceptDrops(False)
        self.request_path.setPlaceholderText("拖入注册/延期申请，或拖入已有授权办理续期；也可点击打开文件")
        self._file_row(form, "申请/授权文件", self.request_path, "打开文件", self.choose_request)
        self.database_path = QLineEdit(str(self._issuance_store.path))
        self.database_path.setReadOnly(True)
        form.addRow("加密记录库（程序同目录）", self.database_path)
        self.database_status = QLabel(self._issuance_store.storage_status +
            ("\n" + self._issuance_store.backup_warning if self._issuance_store.backup_warning else ""))
        self.database_status.setWordWrap(True)
        form.addRow("存储状态", self.database_status)
        self.valid_days = QSpinBox()
        self.valid_days.setRange(1, 3650)
        self.valid_days.setValue(365)
        self.valid_days.setSuffix(" 天")
        form.addRow("账号授权/延长时长", self.valid_days)
        self.role = QComboBox()
        self.role.addItem("普通用户", "USER")
        self.role.addItem("管理员用户", "ADMIN")
        form.addRow("签发账号类型", self.role)
        layout.addLayout(form)
        self.scope_hint = QLabel("新版账号授权可跨电脑安装；每台电脑首次安装后须用密码登录。")
        self.scope_hint.setWordWrap(True)
        layout.addWidget(self.scope_hint)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAcceptDrops(False)
        self.preview.viewport().setAcceptDrops(False)
        layout.addWidget(self.preview, 1)
        self.sign_button = QPushButton("签发授权文件")
        self.sign_button.setEnabled(False)
        self.sign_button.clicked.connect(self.sign_request)
        layout.addWidget(self.sign_button)

    def _file_row(self, form, label, edit, text, action):
        """统一文件选择布局，避免路径框和已加载申请不一致。"""
        row = QHBoxLayout()
        button = QPushButton(text)
        button.clicked.connect(action)
        row.addWidget(edit, 1)
        row.addWidget(button)
        form.addRow(label, row)

    def choose_request(self):
        """完整校验后才允许签发；预览不展示密码派生摘要或嵌套凭据。"""
        path, _ = QFileDialog.getOpenFileName(self, "打开注册/延期申请或已有授权", "",
            "CAN申请及授权 (*.canreq.json *.canauth.json *.canreq *.canauth);;JSON (*.json)")
        if not path:
            return
        self.load_input_file(path)

    def reject_input(self, message):
        """加载失败清除旧选择，避免继续签发之前的账号。"""
        self._request = None
        self._source_authorization_id = None
        self.request_path.clear()
        self.preview.clear()
        self.sign_button.setEnabled(False)
        QMessageBox.critical(self, "申请/授权文件错误", message)

    def load_input_file(self, path):
        """拖入和按钮打开共用流程；读取文件不会自动签发或写入账本。"""
        try:
            request, preview, source_id = load_input(path, self._issuance_store)
            self._request = request
            self._source_authorization_id = source_id
            self.request_path.setText(path)
            self.preview.setPlainText(json.dumps(preview, ensure_ascii=False, indent=2))
            self.valid_days.setEnabled(request["action"] in ("REGISTER", "EXTEND_LICENSE"))
            self.role.setEnabled(request["action"] == "REGISTER")
            self.role.setCurrentIndex(self.role.findData(request.get("current_role", "USER")) if source_id else 0)
            self.sign_button.setText("签发延期授权文件" if request["action"] == "EXTEND_LICENSE" else "签发授权文件")
            self.scope_hint.setText("原授权续期：保留账号、角色和密码，输出新的延期授权文件。" if source_id else
                "账号级授权：同一文件可安装到多台电脑，安装后须用密码登录。"
                if request.get("authorization_scope") == "ACCOUNT" else "旧版申请：签名与账号期限保留，旧canauth同样支持跨电脑导入。")
            self.sign_button.setEnabled(True)
        except Exception as exc:
            self.reject_input(str(exc))

    def sign_request(self):
        """确认后校验私钥和最新授权，所有输出成功后才提示签发完成。"""
        if self._request is None:
            return
        answer = QMessageBox.question(self, "确认签发",
            f"操作：{self._request['action']}\n账号：{self._request['username']}\n{self.scope_hint.text()}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            if self._request["action"] == "REGISTER":
                self._issuance_store.ensure_registration_available(self._request["username"])
            latest = self._issuance_store.latest_authorization(self._request["username"])
            if self._source_authorization_id and (latest is None or
                    latest["payload"]["authorization_id"] != self._source_authorization_id):
                raise ValueError("该账号已有更新授权，请重新拖入最新授权文件")
            key = load_signing_key()
            document = build_document(self._request, key, self.role.currentData(), self.valid_days.value(), latest)
            source = Path(self.request_path.text())
            suggested = suggested_output(source, renewal=bool(self._source_authorization_id))
            output, _ = QFileDialog.getSaveFileName(self, "保存账号授权", str(suggested), "授权文件 (*.canauth.json)")
            if output:
                save_authorization(document, output, self._issuance_store)
                notice = "授权文件已生成，请发给账号使用者。"
                if self._issuance_store.backup_warning:
                    notice += "\n" + self._issuance_store.backup_warning
                QMessageBox.information(self, "签发完成", notice)
        except Exception as exc:
            QMessageBox.critical(self, "签发失败", str(exc))

    def closeEvent(self, event):
        """工具合并窗口关闭时仍独立释放签发数据库连接。"""
        self._issuance_store.close()
        super().closeEvent(event)
