"""版本动态窗口：左侧选历史版本，右侧阅读更新记录，完全离线且不阻塞 CAN 工作线程。"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QListWidget, QPushButton,
    QTextBrowser, QVBoxLayout, QWidget,
)
from ..release_notes import load_release_notes
from ..software_version import SOFTWARE_VERSION, SOFTWARE_AUTHOR

NOTES_STYLE = """
QDialog#releaseNotesDialog { background:#f7f8fa; }
QLabel#notesHeading { color:#303943; font-size:23px; font-weight:600; }
QLabel#notesMuted { color:#87919e; font-size:12px; }
QListWidget#releaseList {
    background:transparent; border:none; outline:0; padding:0 5px 0 0; font-size:13px;
}
QListWidget#releaseList::item { padding:13px 12px; margin:3px 0; border-radius:8px; color:#616e7c; }
QListWidget#releaseList::item:hover { background:#eceff3; }
QListWidget#releaseList::item:selected { background:#e3eaf2; color:#355676; }
QWidget#releaseDetail { background:white; border:1px solid #e4e8ed; border-radius:12px; }
QLabel#releaseVersion { color:#33485f; font-size:21px; font-weight:600; border:none; }
QTextBrowser#releaseChanges { border:none; background:white; color:#4e5d6d; font-size:14px; }
"""


class ReleaseNotesDialog(QDialog):
    """数据来自只读更新记录模块；窗口不执行升级下载，不导出用户数据。"""

    def __init__(self, parent=None):
        """外壳按需创建并复用非模态窗口，读记录不会阻止设备轮询或烧录。"""
        super().__init__(parent)
        self.setWindowTitle("版本动态")
        if parent is not None:
            self.setWindowIcon(parent.windowIcon())
        self.setObjectName("releaseNotesDialog")
        self.setStyleSheet(NOTES_STYLE)
        self.resize(780, 510)
        self.setMinimumSize(640, 420)
        self.releases = load_release_notes()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 23, 26, 20)
        outer.setSpacing(12)
        title = QLabel("每一次更新，都在这里")
        title.setObjectName("notesHeading")
        outer.addWidget(title)
        summary = QLabel(f"软件更新记录  ·  当前版本 v{SOFTWARE_VERSION}  ·  作者 {SOFTWARE_AUTHOR}")
        summary.setObjectName("notesMuted")
        outer.addWidget(summary)
        row = QHBoxLayout()
        row.setSpacing(18)
        self.release_list = QListWidget()
        self.release_list.setObjectName("releaseList")
        self.release_list.setFixedWidth(170)
        for release in self.releases:
            current = "  ·  当前" if release.version == SOFTWARE_VERSION else ""
            self.release_list.addItem(f"v{release.version}{current}\n{release.date}")
        self.release_list.currentRowChanged.connect(self._show_release)
        row.addWidget(self.release_list)
        card = QWidget()
        card.setObjectName("releaseDetail")
        content = QVBoxLayout(card)
        content.setContentsMargins(24, 22, 24, 18)
        self.version_label = QLabel()
        self.version_label.setObjectName("releaseVersion")
        self.date_label = QLabel()
        self.date_label.setObjectName("notesMuted")
        self.changes = QTextBrowser()
        self.changes.setObjectName("releaseChanges")
        self.changes.setOpenExternalLinks(False)
        self.changes.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.version_label)
        content.addWidget(self.date_label)
        content.addSpacing(12)
        content.addWidget(self.changes, 1)
        row.addWidget(card, 1)
        outer.addLayout(row, 1)
        bottom = QHBoxLayout()
        note = QLabel("仅展示软件更新，不改变设备 App 固件版本。")
        note.setObjectName("notesMuted")
        bottom.addWidget(note, 1)
        close = QPushButton("我知道了")
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        outer.addLayout(bottom)
        if self.releases:
            current = next((i for i, item in enumerate(self.releases)
                            if item.version == SOFTWARE_VERSION), 0)
            self.release_list.setCurrentRow(current)
        else:
            self._show_release(-1)

    def _show_release(self, index: int) -> None:
        """用户选择历史条目后切换纯文本详情，条目内容不能执行 HTML 或外部链接。"""
        if index < 0 or index >= len(self.releases):
            self.version_label.setText("暂无更新记录")
            self.date_label.clear()
            self.changes.setPlainText("当前安装包未包含可读取的更新日志，不影响其他功能。")
            return
        release = self.releases[index]
        self.version_label.setText(f"v{release.version}")
        self.date_label.setText(f"发布日期  {release.date}")
        self.changes.setPlainText("\n\n".join("•  " + text for text in release.changes)
                                  or "本版本暂无补充说明。")
