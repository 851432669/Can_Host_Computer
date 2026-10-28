"""Qt应用启动层；只为独立查看器设置样式与高清图标。"""
from pathlib import Path
import sys
from PyQt6.QtGui import QIcon, QFont
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
from .window import ViewerWindow
from app.software_version import SOFTWARE_VERSION

def icon_path():
    """发行版内置原icons高清ICO；源码运行引用同一项目资产。"""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "icons/logo_app.ico"
    return Path(__file__).resolve().parents[3] / "Local/CanPython_Local/icons/logo_app.ico"

def configure_application(app):
    """正常启动和预览复用同一字体/样式；使用Windows中文字体而非低清位图。"""
    app.setApplicationName("CAN管理员工具")
    app.setApplicationVersion(SOFTWARE_VERSION)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setWindowIcon(QIcon(str(icon_path())))
    app.setStyleSheet("""
        QMainWindow, QDialog { background: #f4f7fb; }
        QPushButton { padding: 7px 14px; min-height: 22px; border: 1px solid #d1dce9;
                      border-radius: 6px; background: white; }
        QPushButton:hover { background: #eaf3ff; border-color: #78a6df; }
        QLineEdit, QComboBox { padding: 6px; min-height: 24px; }
        QTableWidget, QPlainTextEdit { background: white; selection-background-color: #d9eaff; }
    """)

def run(check_startup=False):
    """不初始化上位机、CAN或网络服务，用户可以在无板子/无服务器时查看日志。"""
    app = QApplication(sys.argv)
    configure_application(app)
    from admin_tool.shell import AdminManagerWindow
    window = AdminManagerWindow(startup_check=check_startup)
    window.setWindowIcon(app.windowIcon())
    if check_startup:
        # 自检仅初始化隐藏窗口；不加载管理员私钥，不扫描真实账号，不闪现桌面。
        QTimer.singleShot(300, app.quit)
    else:
        window.show()
    return app.exec()
