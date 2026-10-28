"""PyQt6 图形界面层。"""

__all__ = ["MainWindow", "run_gui"]


def __getattr__(name):
    """独立管理员工具复用气泡时不加载CAN控制；主入口仍保持原导出接口。"""
    if name in __all__:
        from . import main_window
        return getattr(main_window, name)
    raise AttributeError(name)

