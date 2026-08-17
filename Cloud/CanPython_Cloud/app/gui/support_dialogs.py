"""问题反馈和消息中心对话框；网络协议由CloudAuthenticationService负责。"""

import html

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMessageBox, QPushButton, QTextBrowser, QTextEdit,
    QVBoxLayout,
)

from ..cloud_auth.display import beijing_text


class FeedbackDialog(QDialog):
    """创建工单，界面和服务端同时校验问题描述10~200字符。"""

    def __init__(self, service, session, parent=None):
        """初始化 FeedbackDialog，保存依赖并建立默认状态。"""
        super().__init__(parent)
        self.service, self.session = service, session
        self.setWindowTitle("创建工单")
        self.resize(540, 430)
        layout = QVBoxLayout(self)
        intro = QLabel("请选择问题分类并简要描述。请勿填写密码、密钥或验证码。")
        intro.setWordWrap(True); layout.addWidget(intro)
        form = QFormLayout()
        self.subject = QLineEdit(); self.subject.setMaxLength(100)
        self.subject.setPlaceholderText("用一句话概括问题")
        self.category = QComboBox(); self.category.addItem("技术问题", "TECHNICAL"); self.category.addItem("其他问题", "OTHER")
        self.priority = QComboBox(); self.priority.addItem("低", "LOW"); self.priority.addItem("中", "MEDIUM"); self.priority.addItem("高", "HIGH"); self.priority.setCurrentIndex(1)
        self.description = QTextEdit(); self.description.setPlaceholderText("请描述问题背景、期望行为以及已经尝试的操作（10~200个字符）")
        self.counter = QLabel("0/200"); self.counter.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.description.textChanged.connect(self._update_count)
        form.addRow("主题", self.subject); form.addRow("分类", self.category); form.addRow("优先级", self.priority); form.addRow("问题描述", self.description)
        layout.addLayout(form); layout.addWidget(self.counter)
        actions = QHBoxLayout(); actions.addStretch(1)
        cancel = QPushButton("取消"); cancel.clicked.connect(self.reject)
        submit = QPushButton("提交工单"); submit.setObjectName("primaryButton"); submit.clicked.connect(self._submit)
        actions.addWidget(cancel); actions.addWidget(submit); layout.addLayout(actions)

    def _update_count(self) -> None:
        """更新update count相关数据或处理结果。"""
        value = self.description.toPlainText()
        if len(value) > 200:
            self.description.blockSignals(True); self.description.setPlainText(value[:200])
            cursor = self.description.textCursor(); cursor.movePosition(QTextCursor.MoveOperation.End); self.description.setTextCursor(cursor)
            self.description.blockSignals(False); value = value[:200]
        self.counter.setText(f"{len(value)}/200")

    def _submit(self) -> None:
        """创建或保存submit相关数据或处理结果。"""
        subject = self.subject.text().strip(); description = self.description.toPlainText().strip()
        if len(subject) < 2:
            QMessageBox.warning(self, "内容不完整", "主题长度应为2~100个字符"); return
        if not 10 <= len(description) <= 200:
            QMessageBox.warning(self, "内容不完整", "问题描述长度应为10~200个字符"); return
        try:
            self.service.create_ticket(self.session, {
                "subject": subject, "category": self.category.currentData(),
                "priority": self.priority.currentData(), "description": description,
            })
        except Exception as exc:
            QMessageBox.warning(self, "提交失败", str(exc)); return
        QMessageBox.information(self, "提交成功", "工单已提交，管理员回复后消息中心会显示红点提醒。")
        self.accept()


class MessageCenterDialog(QDialog):
    """展示本账号历史工单；打开工单详情即标记管理员回复为已读。"""

    def __init__(self, service, session, unread_changed, items=None, parent=None):
        """初始化 MessageCenterDialog，保存依赖并建立默认状态。"""
        super().__init__(parent)
        self.service, self.session, self.unread_changed = service, session, unread_changed
        self.setWindowTitle("消息中心"); self.resize(720, 480)
        layout = QHBoxLayout(self)
        self.list = QListWidget(); self.detail = QTextBrowser()
        layout.addWidget(self.list, 2); layout.addWidget(self.detail, 3)
        self.items = list(items or [])
        self.list.currentRowChanged.connect(self._show_detail)
        self._load() if items is None else self._render_list()

    def _load(self) -> None:
        """查询并返回load相关数据或处理结果。"""
        try: self.items = self.service.tickets(self.session).get("items", [])
        except Exception as exc:
            QMessageBox.warning(self, "消息中心", str(exc)); return
        self._render_list()

    def _render_list(self) -> None:
        """构建或格式化render list相关数据或处理结果。"""
        self.list.clear()
        for item in self.items:
            mark = "● " if item.get("unread") else ""
            self.list.addItem(f"{mark}{item['subject']}  [{item['status']}]")
        if self.items: self.list.setCurrentRow(0)

    def _show_detail(self, row: int) -> None:
        """绑定或切换show detail相关数据或处理结果。"""
        if row < 0 or row >= len(self.items): return
        try: item = self.service.ticket_detail(self.session, self.items[row]["public_id"])
        except Exception as exc:
            QMessageBox.warning(self, "读取工单失败", str(exc)); return
        sections = [
            f"<h3>{html.escape(item['subject'])}</h3>",
            f"<p>{html.escape(item['description'])}</p>",
        ]
        for reply in item.get("replies", []):
            author = "管理员" if reply.get("is_admin") else reply.get("author_username", "用户")
            try: when = beijing_text(reply.get("created_at", ""))
            except ValueError: when = reply.get("created_at", "")
            sections.append(
                f"<hr><b>{html.escape(str(author))}</b>　"
                f"<small>{html.escape(str(when))}</small>"
                f"<p>{html.escape(reply['message'])}</p>"
            )
        self.detail.setHtml("".join(sections))
        self.list.item(row).setText(f"{item['subject']}  [{item['status']}]")
        try: self.unread_changed(self.service.ticket_unread_count(self.session))
        except Exception: pass
