"""现有文本更新接口的轻量桥接；卡片内部不要求主窗口解析字符串。"""
from collections.abc import Callable
from PyQt6.QtWidgets import QLabel


class StatusText(QLabel):
    """保留旧控制器的setText/text接口，以隐藏文本源驱动新卡片中的结构化显示。"""

    def __init__(self, parent, changed: Callable[[str], None]) -> None:
        """设备卡片创建桥接对象；不加入布局、不额外显示旧的一整行状态。"""
        super().__init__(parent)
        self._changed = changed
        self.hide()

    def setText(self, text: str) -> None:
        """MirroredLabel调用；保存原文供回归检查，同时通知卡片刷新对应显示字段。"""
        super().setText(text)
        self._changed(text)

