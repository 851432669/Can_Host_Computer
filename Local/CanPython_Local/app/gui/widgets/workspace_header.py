"""工作区顶栏：统一页面标题和版本动态入口，不依赖硬件、网络或账号权限。"""
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget
from ...software_version import SOFTWARE_VERSION
from ..theme_icons import navigation_icon


class WorkspaceHeader(QWidget):
    """外壳创建顶栏，点击回调由外壳处理；不复用云端工单消息，避免概念混淆。"""

    def __init__(self, open_notes, parent=None):
        """建立紧凑标题行，右侧常驻版本号和消息形态的版本动态按钮。"""
        super().__init__(parent)
        self.setObjectName("workspaceHeader")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(58)
        row = QHBoxLayout(self)
        row.setContentsMargins(22, 0, 20, 0)
        row.setSpacing(14)
        self.title = QLabel("CAN硬件连接")
        self.title.setObjectName("workspaceTitle")
        row.addWidget(self.title)
        row.addStretch(1)
        version = QLabel(f"v{SOFTWARE_VERSION}")
        version.setObjectName("versionChip")
        row.addWidget(version)
        self.notes_button = QPushButton("版本动态")
        self.notes_button.setObjectName("releaseNotesButton")
        self.notes_button.setIcon(navigation_icon("cil-bell.png"))
        self.notes_button.setIconSize(QSize(18, 18))
        self.notes_button.setFixedSize(122, 34)
        self.notes_button.setToolTip("查看软件历史版本与更新日志；不属于设备 App 固件版本")
        self.notes_button.setAccessibleName("软件版本动态")
        self.notes_button.clicked.connect(open_notes)
        row.addWidget(self.notes_button)
        self.badge = QLabel("", self.notes_button)
        self.badge.setFixedSize(6, 6)
        self.badge.setStyleSheet("background:#cf6d72;border-radius:3px;")
        self.badge.move(112, 4)
        self.badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.badge.hide()

    def set_unread(self, unread: bool) -> None:
        """外壳根据本机已读版本设置提示点；不启动轮询，不接入服务器消息。"""
        self.badge.setVisible(unread)
