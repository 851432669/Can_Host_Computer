"""主窗口浅色主题；窗口、导航、顶栏衔接，业务状态和危险操作保留独立色彩。"""
import sys
from PyQt6.QtWidgets import QApplication

WORKSPACE_STYLE = """
QMainWindow, QWidget#windowShell { background: #f5f5f6; }
QWidget#windowShell { font-family: "Microsoft YaHei UI"; font-size: 13px; color: #303943; }
QWidget#navigation { background: #f5f5f6; border-right: 1px solid #e4e6e9; }
QLabel#brand { color: #27313c; font-size: 19px; font-weight: 600; padding: 8px 6px; }
QLabel#editionLabel { color: #89929d; font-size: 11px; padding: 8px 8px; }
QPushButton#navButton {
    background: transparent; color: #58616d; text-align: left;
    padding: 11px 12px; border: none; border-radius: 8px; font-size: 14px;
}
QPushButton#navButton:hover { background: #eaecef; color: #303943; }
QPushButton#navButton:checked { background: #e2e8ef; color: #284d72; font-weight: 600; }
QWidget#workspace { background: #fbfbfc; }
QWidget#workspaceHeader {
    background: #f5f5f6; border-bottom: 1px solid #e4e6e9;
}
QLabel#workspaceTitle { color: #303943; font-size: 17px; font-weight: 600; }
QLabel#versionChip { color: #7c8591; font-size: 12px; padding-right: 4px; }
QPushButton#releaseNotesButton {
    color: #566170; background: transparent; border: 1px solid transparent;
    border-radius: 7px; padding: 0 12px; font-size: 12px;
}
QPushButton#releaseNotesButton:hover { background: #e8ebef; border-color: #e0e4e9; }
QLabel#pageTitle { color: #303943; font-size: 22px; font-weight: 600; }
QLabel { color: #384451; }
QGroupBox {
    background: #ffffff; border: 1px solid #e0e4e9; border-radius: 9px;
    margin-top: 10px; padding-top: 10px; font-weight: 600; color: #46515f;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
QFrame#deviceStatusCard, QFrame#userCard {
    background: white; border: 1px solid #e0e4e9; border-radius: 9px;
}
QLineEdit, QComboBox {
    background: white; color: #384451; min-height: 30px;
    border: 1px solid #dde2e8; border-radius: 6px; padding: 0 8px;
    selection-background-color: #dce7f2; selection-color: #263b50;
}
QLineEdit:focus, QComboBox:focus { border-color: #92a8be; }
QComboBox:disabled, QLineEdit:disabled { background: #f2f3f5; color: #969da6; }
QComboBox#flatComboBox::drop-down { width: 24px; border: none; background: transparent; }
QComboBox#flatComboBox::down-arrow { width: 0; height: 0; image: none; }
QToolButton { background: transparent; color: #788797; border: none; border-radius: 4px; padding: 3px 6px; }
QToolButton:hover { background: #edf1f5; color: #426486; }
QComboBox QAbstractItemView { background: white; selection-background-color: #e5ecf3; }
QPushButton {
    min-height: 30px; background: white; color: #46515f;
    border: 1px solid #dde2e8; border-radius: 6px; padding: 0 12px;
}
QPushButton:hover { background: #f2f4f7; border-color: #bdc9d5; }
QPushButton:disabled { color: #a4abb4; border-color: #e7e9ed; background: #fafafb; }
QPushButton#primaryButton {
    background: #41658a; color: white; border: none; border-radius: 7px; padding: 0 18px;
}
QPushButton#primaryButton:hover { background: #365779; }
QPushButton#dateRangeButton { text-align: left; color: #586b80; }
QFrame#dateRangePopup { background: white; border: 1px solid #d9dfe6; border-radius: 8px; }
QPushButton#dangerButton { color: #ac4f53; background: #fff5f5; border: 1px solid #efcecf; }
QPushButton#dangerButton:hover { background: #ffe9ea; }
QTableWidget, QPlainTextEdit {
    background: white; color: #384451; border: 1px solid #e5e8ed; border-radius: 6px;
    gridline-color: #edf0f3; selection-background-color: #e5edf5; selection-color: #263b50;
}
QHeaderView::section {
    background: #f7f8fa; color: #66717e; border: none;
    border-right: 1px solid #eceef2; border-bottom: 1px solid #e8ebef; padding: 5px;
}
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #cdd2d9; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def style_native_title_bar(window) -> None:
    """主窗口样式层调用：仅为自身 Windows 原生标题栏着色，保留拖动/缩放/系统按钮。"""
    app = QApplication.instance()
    if sys.platform != "win32" or app is None or app.platformName() != "windows":
        return
    try:
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
        api.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        api.restype = ctypes.c_long
        # COLORREF 为 0x00BBGGRR；不支持这些属性的旧系统会自行保留默认外观。
        for attribute, color in ((35, 0x00F6F5F5), (36, 0x003C3127)):
            value = ctypes.c_uint(color)
            api(int(window.winId()), attribute, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass
