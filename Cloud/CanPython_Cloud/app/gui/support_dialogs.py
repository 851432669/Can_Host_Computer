"""问题反馈和消息中心对话框；网络协议由CloudAuthenticationService负责。"""

import html

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPushButton, QTextBrowser, QTextEdit, QVBoxLayout,
)
from app.gui.popovers import PopoverMessageBox as QMessageBox

from ..cloud_auth.display import beijing_text
from .widgets.soft_dialog import SoftDialog


class FeedbackDialog(SoftDialog):
    """创建工单，界面和服务端同时校验问题描述10~200字符。"""

    def __init__(self, service, session, parent=None):
        """初始化 FeedbackDialog，保存依赖并建立默认状态。"""
        super().__init__("创建工单", parent)
        self.service, self.session = service, session
        self.resize(610, 565)
        self.add_heading("创建工单", "告诉我们遇到的问题，我们会尽快处理。请勿填写密码、密钥或验证码。")

        self.subject = QLineEdit(); self.subject.setMaxLength(100)
        self.subject.setPlaceholderText("用一句话概括问题")
        self.category = QComboBox(); self.category.addItem("技术问题", "TECHNICAL"); self.category.addItem("其他问题", "OTHER")
        self.priority = QComboBox(); self.priority.addItem("低", "LOW"); self.priority.addItem("中", "MEDIUM"); self.priority.addItem("高", "HIGH"); self.priority.setCurrentIndex(1)
        self.description = QTextEdit(); self.description.setPlaceholderText("请描述问题背景、期望行为以及已经尝试的操作（10~200个字符）")
        self.description.setMinimumHeight(175)
        self.counter = QLabel("0/200"); self.counter.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.counter.setObjectName("softCounter")
        self.description.textChanged.connect(self._update_count)

        self.content.addWidget(self._field_label("主题")); self.content.addWidget(self.subject)
        choices = QHBoxLayout(); choices.setSpacing(12)
        choices.addWidget(self._choice_group("分类", self.category), 1)
        choices.addWidget(self._choice_group("优先级", self.priority), 1)
        self.content.addLayout(choices)
        self.content.addWidget(self._field_label("问题描述")); self.content.addWidget(self.description)
        self.content.addWidget(self.counter)

        actions = QHBoxLayout(); actions.addStretch(1)
        cancel = QPushButton("取消"); cancel.clicked.connect(self.reject)
        submit = QPushButton("提交工单"); submit.setObjectName("softPrimary"); submit.clicked.connect(self._submit)
        actions.addWidget(cancel); actions.addWidget(submit); self.content.addLayout(actions)

    @staticmethod
    def _field_label(text: str) -> QLabel:
        """创建统一的字段标题，避免各输入项样式不一致。"""
        label = QLabel(text); label.setObjectName("fieldLabel")
        return label

    def _choice_group(self, title: str, control: QComboBox) -> QFrame:
        """把下拉选择项封装成可复用的纵向字段组。"""
        group = QFrame(); layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(6)
        layout.addWidget(self._field_label(title)); layout.addWidget(control)
        return group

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
        self.accept()
        QMessageBox.information(self.parentWidget() or self, "提交成功", "工单已提交，管理员回复后消息中心会显示红点提醒。")


class MessageCenterDialog(SoftDialog):
    """展示本账号历史工单；打开工单详情即标记管理员回复为已读。"""

    def __init__(self, service, session, unread_changed, items=None, parent=None):
        """初始化 MessageCenterDialog，保存依赖并建立默认状态。"""
        super().__init__("消息中心", parent)
        self.service, self.session, self.unread_changed = service, session, unread_changed
        self.resize(820, 540)
        self.add_heading("消息中心", "查看问题反馈进度和管理员回复")
        layout = QHBoxLayout(); layout.setSpacing(14)
        self.list = QListWidget(); self.detail = QTextBrowser()
        self.list.setMinimumWidth(280)
        self.detail.setOpenExternalLinks(False)
        layout.addWidget(self.list, 2); layout.addWidget(self.detail, 3)
        self.content.addLayout(layout, 1)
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
            "<style>body{color:#344967;font-family:'Microsoft YaHei';line-height:1.55;}"
            "h2{color:#263b5e;} .meta{color:#8290a5;font-size:12px;}"
            ".reply{background:#f3f6ff;border-radius:10px;padding:10px;margin-top:12px;}</style>",
            f"<h2>{html.escape(item['subject'])}</h2>",
            f"<p>{html.escape(item['description'])}</p>",
        ]
        for reply in item.get("replies", []):
            author = "管理员" if reply.get("is_admin") else reply.get("author_username", "用户")
            try: when = beijing_text(reply.get("created_at", ""))
            except ValueError: when = reply.get("created_at", "")
            sections.append(
                f"<div class='reply'><b>{html.escape(str(author))}</b>　"
                f"<span class='meta'>{html.escape(str(when))}</span>"
                f"<p>{html.escape(reply['message'])}</p></div>"
            )
        self.detail.setHtml("".join(sections))
        self.list.item(row).setText(f"{item['subject']}  [{item['status']}]")
        try: self.unread_changed(self.service.ticket_unread_count(self.session))
        except Exception: pass
