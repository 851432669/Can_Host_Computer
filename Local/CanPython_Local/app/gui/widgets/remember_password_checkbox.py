"""QQ 风格圆形记住密码控件；仅改变绘制，保留 QCheckBox 的键盘、信号和无障碍语义。"""
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QCheckBox, QStyle, QStyleOptionButton

REMEMBER_STYLE = """
QCheckBox { color:#7d8c9d; font-size:12px; spacing:6px; background:transparent; }
QCheckBox::indicator {
    width:14px; height:14px; border:1px solid #b8c9d7;
    border-radius:8px; background:rgba(255,255,255,80);
}
QCheckBox::indicator:hover { border-color:#79bce7; }
QCheckBox::indicator:checked { image:none; background:#80c5f5; border-color:#73b9e9; }
QCheckBox::indicator:disabled { background:#edf1f5; border-color:#d1d9e0; }
"""


class RememberPasswordCheckBox(QCheckBox):
    """登录记忆控制器创建；勾选事件仍由原 LoginMemory 处理，绘图层不读写密码。"""

    def __init__(self, parent=None):
        """建立圆形空框；选中效果由样式和矢量对勾组成，不引入低清图片。"""
        super().__init__("记住密码", parent)
        self.setObjectName("rememberPassword")
        self.setStyleSheet(REMEMBER_STYLE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        """保留 Qt 标签/焦点绘制，在圆形选中背景上补充可缩放的白色对勾。"""
        super().paintEvent(event)
        if not self.isChecked():
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#ffffff" if self.isEnabled() else "#b7c2cd"), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        painter.drawPolyline(QPolygonF([
            QPointF(x + w * .23, y + h * .51),
            QPointF(x + w * .43, y + h * .70),
            QPointF(x + w * .77, y + h * .30),
        ]))
        painter.end()
