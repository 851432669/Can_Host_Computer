"""矢量 Logo 主体与受光；柔光仅作底层，轮廓始终按当前设备像素绘制。"""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from .opening_palette import color


class LogoLighting:
    """沿既有品牌轮廓绘制浅银蓝底及原色材质，不再出现黑色剪影。"""

    def __init__(self, logo, glow_mask, palette):
        self.width, self.height = logo["width"], logo["height"]
        self.glow = glow_mask.copy()
        painter = QPainter(self.glow)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(self.glow.rect(), color(palette.aurora))
        painter.end()
        self.paths = []
        for item in logo["paths"]:
            path = QPainterPath()
            for command, *values in item["commands"]:
                {"M": path.moveTo, "C": path.cubicTo, "Z": path.closeSubpath}[command](*values)
            bounds = path.boundingRect()
            base = QColor(item["color"])
            material = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
            material.setColorAt(0, base.lighter(170))
            material.setColorAt(.42, base.lighter(112))
            material.setColorAt(1, base.darker(120))
            metal = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
            for position, tint in ((0, "#DCEBFA"), (.32, "#BDD5EA"), (1, "#7397B8")):
                metal.setColorAt(position, color(tint))
            rim = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
            rim.setColorAt(0, color("#D3F7FF", 220))
            rim.setColorAt(.5, color("#5FAFE6", 100))
            rim.setColorAt(1, color(palette.aurora, 130))
            highlight = QRadialGradient(QPointF(bounds.left()+bounds.width()*.3,
                                              bounds.top()+bounds.height()*.15), bounds.width()*.8)
            highlight.setColorAt(0, color("#C8F8FF", 75))
            highlight.setColorAt(1, color("#C8F8FF", 0))
            self.paths.append((path, material, metal, rim, highlight))
        self.target = QRectF(127, 305, 640, 300)
        self.glow_target = self.target.adjusted(-100*640/self.width, -100*300/self.height,
                                               100*640/self.width, 100*300/self.height)

    def _draw(self, painter, colored):
        for path, material, metal, rim, highlight in self.paths:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(material if colored else metal)
            painter.drawPath(path)
            if colored:
                painter.setBrush(highlight)
                painter.drawPath(path)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(rim, 1.25)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(path)

    def paint(self, painter, assets, reveal, opacity, glow):
        """保留原上色进度及40源像素的柔和前缘；主体不经过位图放大。"""
        painter.save()
        inherited = painter.opacity()
        painter.setOpacity(inherited * glow * .18)
        painter.drawPixmap(self.glow_target, self.glow, QRectF(self.glow.rect()))
        painter.setOpacity(inherited)
        painter.translate(self.target.topLeft())
        painter.scale(self.target.width()/self.width, self.target.height()/self.height)
        self._draw(painter, False)
        edge = self.height * (1.4*reveal-.2)
        if opacity > 0 and edge > -20:
            painter.save()
            painter.setClipRect(QRectF(-2, -2, self.width+4, max(0, edge-20+2)))
            painter.setOpacity(inherited * opacity)
            self._draw(painter, True)
            painter.restore()
            # 矢量裁剪条带只处理上色前缘，其余主体保持一次绘制与清晰边界。
            for index in range(12):
                top = edge-20+index*40/12
                if top < -40 or top > self.height+2:
                    continue
                painter.save()
                painter.setClipRect(QRectF(-2, top, self.width+4, 40/12))
                painter.setOpacity(inherited * opacity * (1-(index+.5)/12))
                self._draw(painter, True)
                painter.restore()
        painter.restore()
