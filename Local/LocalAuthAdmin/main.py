"""管理员离线授权签发工具；私钥只保留在管理员电脑，不进入CAN上位机。"""

from __future__ import annotations

import base64
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QComboBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CANPYTHON = PROJECT_ROOT / "CanPython"
if str(CANPYTHON) not in sys.path:
    sys.path.insert(0, str(CANPYTHON))

ADMIN_HOME = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)

from app.auth.crypto import (  # noqa: E402
    AUTHORIZATION_FORMAT,
    REQUEST_FORMAT,
    canonical_json,
)
from issuance_store import IssuanceStore  # noqa: E402


def utc_text(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


BEIJING_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def bjt_text(value: datetime) -> str:
    return value.astimezone(BEIJING_TZ).isoformat(timespec="seconds")


class AdminWindow(QMainWindow):
    """查看申请内容并用管理员Ed25519私钥签发一次性授权文件。"""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("CAN上位机本地授权签发工具")
        bundle_root = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT / "CanPython"))
        icon = bundle_root / "icons" / "logo_420x420.png"
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(760, 560)
        self._request: dict[str, object] | None = None
        self._issuance_store = IssuanceStore()

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        form = QFormLayout()

        self.private_key = QLineEdit(str(ADMIN_HOME / "keys" / "admin_private_key.pem"))
        key_button = QPushButton("选择私钥")
        key_button.clicked.connect(self.choose_key)
        key_row = QHBoxLayout()
        key_row.addWidget(self.private_key)
        key_row.addWidget(key_button)
        form.addRow("管理员私钥", key_row)

        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("私钥未加密时留空")
        form.addRow("私钥密码", self.password)

        self.request_path = QLineEdit()
        request_button = QPushButton("打开申请文件")
        request_button.clicked.connect(self.choose_request)
        request_row = QHBoxLayout()
        request_row.addWidget(self.request_path)
        request_row.addWidget(request_button)
        form.addRow("申请文件", request_row)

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

        layout.addWidget(QLabel("申请内容（签发前必须核对账号、操作和电脑ID）"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview, 1)

        self.sign_button = QPushButton("签发授权文件")
        self.sign_button.setEnabled(False)
        self.sign_button.clicked.connect(self.sign_request)
        layout.addWidget(self.sign_button)

    def choose_key(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择管理员私钥", "", "PEM私钥 (*.pem)")
        if path:
            self.private_key.setText(path)

    def choose_request(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "打开本地授权申请", "", "授权申请 (*.canreq.json);;JSON (*.json)"
        )
        if not path:
            return
        try:
            request = json.loads(Path(path).read_text(encoding="utf-8"))
            if request.get("format") != REQUEST_FORMAT:
                raise ValueError("申请文件版本不正确")
            required = ("request_id", "action", "username", "machine_id", "created_at_utc", "nonce")
            if any(not request.get(name) for name in required):
                raise ValueError("申请文件字段不完整")
            if request["action"] not in (
                "REGISTER", "RESET_PASSWORD", "LOGIN", "EXTEND_LICENSE"
            ):
                raise ValueError("申请操作不受支持")
            if request["action"] == "REGISTER":
                # 打开申请时先提示一次，避免管理员填写完参数后才发现账号重复。
                self._issuance_store.ensure_registration_available(
                    str(request["username"])
                )
            self._request = request
            self.request_path.setText(path)
            safe_preview = dict(request)
            if "password" in safe_preview:
                safe_preview["password"] = {
                    "algorithm": safe_preview["password"].get("algorithm"),
                    "iterations": safe_preview["password"].get("iterations"),
                    "salt": "（已隐藏）",
                    "hash": "（已隐藏）",
                }
            self.preview.setPlainText(json.dumps(safe_preview, ensure_ascii=False, indent=2))
            changes_term = request["action"] in ("REGISTER", "EXTEND_LICENSE")
            self.valid_days.setEnabled(changes_term)
            self.role.setEnabled(request["action"] == "REGISTER")
            self.sign_button.setEnabled(True)
        except Exception as exc:
            self._request = None
            self.sign_button.setEnabled(False)
            QMessageBox.critical(self, "申请文件错误", str(exc))

    def sign_request(self) -> None:
        if self._request is None:
            return
        answer = QMessageBox.question(
            self,
            "确认签发",
            f"确认授权操作：{self._request['action']}\n"
            f"账号：{self._request['username']}\n"
            f"电脑ID：{self._request['machine_id']}？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            if self._request["action"] == "REGISTER":
                # 实际签发前再次查询，防止申请打开后被另一个签发工具抢先注册。
                self._issuance_store.ensure_registration_available(
                    str(self._request["username"])
                )
            password = self.password.text().encode("utf-8") or None
            key = serialization.load_pem_private_key(
                Path(self.private_key.text().strip()).read_bytes(), password=password
            )
            if not isinstance(key, Ed25519PrivateKey):
                raise ValueError("管理员私钥不是Ed25519密钥")
            now = datetime.now(timezone.utc)
            action = str(self._request["action"])
            if action == "REGISTER":
                role = self.role.currentData()
                authorization_days = self.valid_days.value()
                start = now
                end = start + timedelta(days=authorization_days)
                registered_at_bjt = bjt_text(now)
            elif action == "EXTEND_LICENSE":
                role = self._request.get("current_role", "USER")
                authorization_days = self.valid_days.value()
                current_end_text = str(self._request.get("current_authorization_end_utc", ""))
                current_end = datetime.fromisoformat(current_end_text.replace("Z", "+00:00"))
                start = max(now, current_end)
                end = start + timedelta(days=authorization_days)
                registered_at_bjt = self._request.get("current_registered_at_bjt", "")
            else:
                # 修改密码和授权登录只确认身份，不允许暗中改变原授权期限。
                role = self._request.get("current_role", "USER")
                authorization_days = int(self._request.get("current_authorization_days", 0))
                start = datetime.fromisoformat(
                    str(self._request["current_authorization_start_utc"]).replace("Z", "+00:00")
                )
                end = datetime.fromisoformat(
                    str(self._request["current_authorization_end_utc"]).replace("Z", "+00:00")
                )
                registered_at_bjt = self._request.get("current_registered_at_bjt", "")
            payload = {
                "authorization_id": str(uuid.uuid4()),
                "request": self._request,
                "authorized_at_utc": utc_text(now),
                "authorized_at_bjt": bjt_text(now),
                "registered_at_bjt": registered_at_bjt,
                "role": role,
                "authorization_days": authorization_days,
                "authorization_start_utc": utc_text(start),
                "authorization_end_utc": utc_text(end),
                "authorization_start_bjt": bjt_text(start),
                "authorization_end_bjt": bjt_text(end),
            }
            document = {
                "format": AUTHORIZATION_FORMAT,
                "payload": payload,
                "signature": base64.b64encode(key.sign(canonical_json(payload))).decode("ascii"),
            }
            source = Path(self.request_path.text())
            suggested = source.with_name(source.stem.replace(".canreq", "") + ".canauth.json")
            output, _ = QFileDialog.getSaveFileName(
                self, "保存授权文件", str(suggested), "授权文件 (*.canauth.json)"
            )
            if not output:
                return
            output_path = Path(output)
            authorization_id = str(payload["authorization_id"])
            temporary_path = output_path.with_name(
                f".{output_path.name}.{authorization_id}.tmp"
            )
            recorded = False
            try:
                # 先写同目录临时文件，再登记数据库并原子替换，避免生成半截授权文件。
                temporary_path.write_text(
                    json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                self._issuance_store.record_issuance(document)
                recorded = True
                os.replace(temporary_path, output_path)
            except Exception:
                if recorded:
                    self._issuance_store.remove_issuance(authorization_id)
                raise
            finally:
                temporary_path.unlink(missing_ok=True)
            QMessageBox.information(self, "签发完成", "授权文件已生成，可以发回申请人导入。")
        except Exception as exc:
            QMessageBox.critical(self, "签发失败", str(exc))

    def closeEvent(self, event) -> None:
        """关闭签发工具时释放SQLite句柄，确保签发记录完整落盘。"""
        self._issuance_store.close()
        super().closeEvent(event)


def main() -> int:
    app = QApplication.instance() or QApplication([])
    window = AdminWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
