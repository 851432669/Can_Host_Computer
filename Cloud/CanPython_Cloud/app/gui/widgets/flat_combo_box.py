"""浅色选择框：保留 Qt 下拉/键盘行为，只以绘图替换原生立体箭头，避免新增图片依赖。"""
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QComboBox


class FlatComboBox(QComboBox):
    """连接参数页面使用的轻量样式控件；不持有设备配置或处理连接逻辑。"""

    def __init__(self, parent=None):
        """由页面创建，固定样式选择器以避免影响其他对话框中的标准选择框。"""
        super().__init__(parent)
        self.setObjectName("flatComboBox")

    def paintEvent(self, event):
        """先交给 Qt 绘制文本与边框，再按实际 DPI 绘制矢量小箭头。"""
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#758292" if self.isEnabled() else "#b3bbc4"), 1.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        x, y = self.width() - 13.0, self.height() / 2.0
        painter.drawPolyline(QPolygonF([
            QPointF(x - 3, y - 1.5), QPointF(x, y + 1.5), QPointF(x + 3, y - 1.5),
        ]))
        painter.end()
