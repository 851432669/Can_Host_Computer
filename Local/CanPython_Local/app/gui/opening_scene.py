"""按设备像素实时绘制极光、蓝图网格、Logo 上色及字标扫光。"""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient

from .opening_palette import color, exit_amount


def progress(t, start, duration):
    """所有分镜共用同一毫秒时钟，掉帧不延长动画。"""
    value = max(0.0, min(1.0, (t - start) / duration))
    return value * value * (3 - 2 * value)


class OpeningScene:
    """背景铺满窗口；中央构图独立等比布局，避免整帧图比例产生黑边。"""

    def __init__(self, assets):
        self.assets = assets
        self.palette = assets.palette

    def paint(self, painter, rect, t, exit_ms=0):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(rect, QColor(self.palette.background))
        width, height = rect.width(), rect.height()
        rise = progress(t, 0, 2000)
        retreat = exit_amount(exit_ms)
        painter.save()
        painter.setOpacity(rise * (1 - retreat))
        painter.drawPixmap(QRectF(0, (-200 + 440 * rise + 80 * retreat) * height / 640,
                                  width, 840 * height / 640),
                           self.assets.background, QRectF(self.assets.background.rect()))
        painter.restore()
        if t < 2000:
            return
        painter.save()
        scale = min(width / 960, height / 640)
        painter.translate(width / 2 - 100 * scale, height / 2 - 120 * scale)
        painter.scale(200 * scale / 894, 240 * scale / 1080)
        painter.setOpacity(progress(t, 2000, 200) * (1 - retreat))
        self._grid(painter, t - 2000)
        self._logo(painter, t - 2000)
        self._wordmark(painter, t - 2000)
        painter.restore()

    def _line(self, painter, start, end, t, delay, duration, dashed=False):
        amount = progress(t, delay, duration)
        if not amount:
            return
        pen = QPen(color(self.palette.grid, 65 if dashed else 85))
        pen.setWidthF(0.8)
        pen.setCosmetic(True)
        if dashed:
            pen.setDashPattern([5, 3])
        painter.setPen(pen)
        x, y = start
        dx, dy = end
        painter.drawLine(QPointF(x, y), QPointF(x + (dx - x) * amount,
                                               y + (dy - y) * amount))

    def _grid(self, painter, t):
        for start, end, delay in (
            ((0, 221), (894, 221), 140), ((113, 112), (113, 783), 140),
            ((894, 673), (0, 673), 380), ((781, 783), (781, 112), 380),
        ):
            self._line(painter, start, end, t, delay, 400)
        for index, y in enumerate((334, 447, 560)):
            self._line(painter, (0, y), (894, y), t, 200 + index * 35, 400, True)
        for index, x in enumerate((223, 335, 447, 559, 671)):
            self._line(painter, (x, 112), (x, 783), t, 220 + index * 30, 400, True)
        self._line(painter, (0, 145), (894, 750), t, 240, 500, True)
        self._line(painter, (894, 144), (0, 749), t, 350, 500, True)
        for x, y, delay in ((113, 221, 340), (781, 221, 600),
                            (113, 673, 600), (781, 673, 680)):
            pen = QPen(color(self.palette.grid, 180 * progress(t, delay, 220)))
            pen.setCosmetic(True)
            pen.setWidthF(0.8)
            painter.setPen(pen)
            painter.drawLine(QPointF(x - 9, y), QPointF(x + 9, y))
            painter.drawLine(QPointF(x, y - 9), QPointF(x, y + 9))

    def _logo(self, painter, t):
        painter.save()
        halo = QRadialGradient(QPointF(447, 455), 370)
        halo.setColorAt(0, color(self.palette.aurora, 32 * progress(t, 500, 1500)))
        halo.setColorAt(1, color(self.palette.aurora, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(77, 85, 740, 740))
        self.assets.lighting.paint(painter, self.assets, progress(t, 800, 1200),
                                   progress(t, 720, 900), progress(t, 500, 1500))
        painter.restore()

    def _wordmark(self, painter, t):
        painter.save()
        reveal = progress(t, 250, 900)
        painter.setClipRect(QRectF(40, 870, 814 * reveal, 170))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.palette.font))
        painter.drawPath(self.assets.wordmark)
        painter.restore()
        if 0 < reveal < 1:
            painter.save()
            edge = 40 + 814 * reveal
            band = QLinearGradient(edge - 70, 0, edge + 30, 0)
            band.setColorAt(0, QColor(20, 110, 255, 0))
            band.setColorAt(.7, QColor(39, 198, 255, 90))
            band.setColorAt(1, QColor(20, 110, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(band)
            painter.drawPath(self.assets.wordmark)
            painter.restore()
