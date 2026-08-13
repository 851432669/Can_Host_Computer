"""兼容入口；PyQt6 界面实现位于 ``app.gui`` 包。"""

from .gui.main_window import MainWindow, run_gui

__all__ = ["MainWindow", "run_gui"]
