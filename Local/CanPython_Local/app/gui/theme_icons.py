"""浅色导航图标适配：复用 icons 资源，按透明度着色，不修改原图文件。"""
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from .resources import icon_path


def navigation_icon(name: str, color: str = "#566170") -> QIcon:
    """外壳调用此接口取得灰色图标，多尺寸缓存兼容高 DPI，原图仍由资源层定位。"""
    source = QPixmap(str(icon_path(name)))
    if source.isNull():
        return QIcon()
    icon = QIcon()
    for side in (20, 40, 60):
        pixmap = source.scaled(QSize(side, side), Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        painter = QPainter(pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor(color))
        painter.end()
        icon.addPixmap(pixmap)
    return icon
