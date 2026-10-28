"""全局消息API兼容层：提示非阻塞，确认保留明确的Yes/No结果和安全默认值。"""
from PyQt6.QtWidgets import QMessageBox as _QtMessageBox
from .popover_card import PopoverCard


class PopoverMessageBox:
    """只复用Qt按钮枚举；所有实际窗口都由气泡卡片创建。"""
    StandardButton = _QtMessageBox.StandardButton

    @classmethod
    def _notice(cls, parent, title, message, level, *, file_path=None):
        owner = parent.window() if parent is not None else None
        if owner is not None:
            previous = getattr(owner, "_notice_popover", None)
            if previous is not None:
                previous.close()
                previous.deleteLater()
        card = PopoverCard(parent, title, message, level=level, file_path=file_path)
        card.add_button("知道了", card.accept, primary=True, default=True)
        if owner is not None:
            owner._notice_popover = card
        else:
            cls._unparented = card
        if parent is None:
            # 启动失败可能尚未进入应用事件循环，保留气泡直到用户关闭。
            card.exec()
        else:
            card.show()
        return cls.StandardButton.Ok

    @classmethod
    def information(cls, parent, title, message, *args, **kwargs):
        return cls._notice(parent, title, message, "info", file_path=kwargs.get("file_path"))

    @classmethod
    def warning(cls, parent, title, message, *args, **kwargs):
        return cls._notice(parent, title, message, "warning")

    @classmethod
    def critical(cls, parent, title, message, *args, **kwargs):
        return cls._notice(parent, title, message, "error")

    @classmethod
    def question(cls, parent, title, message, buttons=None, defaultButton=None):
        """退出、外部点击、Esc始终返回No；只有明确点击确认才返回Yes。"""
        card = PopoverCard(parent, title, message, level="question")
        card.choice = cls.StandardButton.No
        def choose(value):
            card.choice = value
            card.accept()
        card.add_button("取消", lambda: choose(cls.StandardButton.No), default=True)
        card.add_button("确认", lambda: choose(cls.StandardButton.Yes), primary=True)
        card.exec()
        choice = card.choice
        card.deleteLater()
        return choice


def show_notice(parent, title, message, *, level="info", file_path=None):
    """云端登录的既有入口委托同一气泡组件，保留路径复制和打开目录。"""
    return PopoverMessageBox._notice(parent, title, message, level, file_path=file_path)
