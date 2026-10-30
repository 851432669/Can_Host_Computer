"""读取开场场景的原始高清素材，绘制时不再放大低分辨率截图。"""
import json
from zipfile import BadZipFile, ZipFile

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainterPath, QPixmap, QTransform

from .opening_lighting import LogoLighting
from .opening_palette import resolve_palette


class OpeningAssets:
    """OpeningScene 一次加载背景、Logo、字标；PNG 使用 Qt 内置解码。"""

    def __init__(self, path, palette=None):
        self.palette = resolve_palette(palette)
        with ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            if not isinstance(manifest, dict) or manifest.get("format") != "WISDOM_OPENING_SCENE_V2":
                raise ValueError("开场动画素材格式不正确")
            for name in ("background", "logo", "logo_glow", "logo_rim"):
                pixmap = QPixmap()
                resource = "background_" + self.palette.key if name == "background" else name
                if not pixmap.loadFromData(archive.read(resource + ".png"), "PNG"):
                    raise ValueError("开场动画素材无法解码")
                setattr(self, name, pixmap)
            outlines = json.loads(archive.read("wordmark.json"))
            if not isinstance(outlines, dict) or outlines.get("format") != "QPAINTER_GLYPHS_V1":
                raise ValueError("开场字标轮廓格式不正确")
            self.wordmark = QPainterPath()
            self.wordmark.setFillRule(Qt.FillRule.WindingFill)
            for glyph in outlines["glyphs"]:
                path = QPainterPath()
                for command, *values in glyph["commands"]:
                    methods = {"M": path.moveTo, "L": path.lineTo, "Q": path.quadTo,
                               "C": path.cubicTo, "Z": path.closeSubpath}
                    methods[command](*values)
                self.wordmark.addPath(QTransform.fromTranslate(glyph["x"], glyph["y"]).map(path))
            if self.wordmark.isEmpty():
                raise ValueError("开场字标轮廓不可为空")
            logo = json.loads(archive.read("logo.json"))
            if not isinstance(logo, dict) or logo.get("format") != "QPAINTER_LOGO_V1":
                raise ValueError("Logo轮廓格式不正确")
            if (not all(isinstance(logo.get(key), (int, float)) and 0 < logo[key] <= 8192
                        for key in ("width", "height"))
                    or not isinstance(logo.get("paths"), list) or len(logo["paths"]) != 4):
                raise ValueError("Logo轮廓尺寸或色块无效")
        self.lighting = LogoLighting(logo, self.logo_glow, self.palette)
        self.duration_ms = 5040


ASSET_ERRORS = (OSError, ValueError, KeyError, TypeError, BadZipFile, RuntimeError)
