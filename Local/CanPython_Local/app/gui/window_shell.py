"""四页工作台外壳：只负责导航、顶栏和版本动态，不参与 CAN、授权或审计流程。"""
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)
from ..software_version import SOFTWARE_VERSION
from .release_notes_dialog import ReleaseNotesDialog
from .theme_icons import navigation_icon
from .widgets.workspace_header import WorkspaceHeader

PAGE_TITLES = ("CAN硬件连接", "固件烧录", "设备诊断", "用户中心")
NAV_ITEMS = (
    ("CAN连接", "cil-link.png"), ("固件烧录", "cil-arrow-circle-bottom.png"),
    ("设备诊断", "cil-power-standby.png"), ("用户中心", "cil-user.png"),
)


class WindowShell(QWidget):
    """主窗口注入页面栈和切换回调，两款客户端复用同样的外观与本机已读记忆。"""

    def __init__(self, pages, settings, edition, switch_page, parent=None):
        """建立浅色侧栏和顶栏；原页面控件及其业务回调完整保留。"""
        super().__init__(parent)
        self.setObjectName("windowShell")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.settings, self.edition = settings, edition
        self._release_dialog = None
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        navigation = QWidget()
        navigation.setObjectName("navigation")
        navigation.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        navigation.setFixedWidth(186)
        nav = QVBoxLayout(navigation)
        nav.setContentsMargins(14, 20, 14, 16)
        nav.setSpacing(8)
        brand = QLabel("STM32 CAN\n升级工具")
        brand.setObjectName("brand")
        nav.addWidget(brand)
        nav.addSpacing(12)
        self.navigation_buttons = []
        for index, (text, asset) in enumerate(NAV_ITEMS):
            button = QPushButton(text)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setIcon(navigation_icon(asset))
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(lambda checked=False, page=index: switch_page(page))
            nav.addWidget(button)
            self.navigation_buttons.append(button)
        nav.addStretch(1)
        edition_label = QLabel("Local · 离线工作台" if edition == "local" else "Cloud · 云端工作台")
        edition_label.setObjectName("editionLabel")
        nav.addWidget(edition_label)
        outer.addWidget(navigation)
        workspace = QWidget()
        workspace.setObjectName("workspace")
        workspace.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        column = QVBoxLayout(workspace)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.header = WorkspaceHeader(self.open_release_notes)
        column.addWidget(self.header)
        column.addWidget(pages, 1)
        outer.addWidget(workspace, 1)
        # 标题提升到统一顶栏，取消前三页顶部重复标题；不隐藏用户中心卡片的“当前用户”。
        for index in range(min(3, pages.count())):
            page = pages.widget(index)
            title = page.layout().itemAt(0).widget()
            if isinstance(title, QLabel) and title.objectName() == "pageTitle":
                title.hide()
        pages.currentChanged.connect(self.set_page)
        self.set_page(pages.currentIndex())
        seen = str(settings.value(self._seen_key(), ""))
        self.header.set_unread(seen != SOFTWARE_VERSION)

    def _seen_key(self) -> str:
        """本机仅记忆当前软件版本是否读过；Local/Cloud 分开，不存密码或用户隐私。"""
        return f"release_notes/{self.edition}/last_seen_version"

    def set_page(self, index: int) -> None:
        """页面栈变化后更新顶栏和选中项，不调用设备线程。"""
        if 0 <= index < len(PAGE_TITLES):
            self.header.title.setText(PAGE_TITLES[index])
            for item, button in enumerate(self.navigation_buttons):
                button.setChecked(item == index)

    def open_release_notes(self) -> None:
        """非模态打开内置更新日志；重复点击复用窗口并清除当前版本提示点。"""
        if self._release_dialog is None:
            self._release_dialog = ReleaseNotesDialog(self.window())
        self._release_dialog.show()
        self._release_dialog.raise_()
        self._release_dialog.activateWindow()
        try:
            self.settings.setValue(self._seen_key(), SOFTWARE_VERSION)
            self.settings.sync()
        except OSError:
            # 记忆失败不阻止阅读，更不能中断当前烧录。
            pass
        self.header.set_unread(False)
