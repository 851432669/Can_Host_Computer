"""开场两套浅色配色；OpeningOverlay 从现有界面设置读取，不另建窗口。"""
from dataclasses import dataclass

from PyQt6.QtCore import QEasingCurve, QPointF
from PyQt6.QtGui import QColor


@dataclass(frozen=True)
class OpeningPalette:
    key: str
    name: str
    background: str
    grid: str
    aurora: str
    font: str


PALETTES = {
    "ice_blue_white": OpeningPalette(
        "ice_blue_white", "冰蓝白", "#F4F8FC", "#51799E", "#117DCF", "#284D72"),
    "silver_electric_blue": OpeningPalette(
        "silver_electric_blue", "银灰电蓝", "#E7ECF2", "#456C96", "#0047C2", "#264563"),
}
DEFAULT_PALETTE = "silver_electric_blue"
PALETTE_SETTING = "appearance/opening_palette"
EXIT_DURATION_MS = 800


def resolve_palette(key=None):
    """旧配置或无效值安全回到默认银灰电蓝，不影响登录交接。"""
    return PALETTES.get(key, PALETTES[DEFAULT_PALETTE]) if isinstance(key, str) else PALETTES[DEFAULT_PALETTE]


def window_palette(window):
    settings = getattr(window, "_settings", None)
    key = settings.value(PALETTE_SETTING, DEFAULT_PALETTE) if settings is not None else None
    return resolve_palette(key)


def color(value, alpha=255):
    result = QColor(value)
    result.setAlpha(max(0, min(255, round(alpha))))
    return result


_EXIT_EASING = QEasingCurve(QEasingCurve.Type.BezierSpline)
_EXIT_EASING.addCubicBezierSegment(QPointF(.42, 0), QPointF(.58, 1), QPointF(1, 1))


def exit_amount(elapsed_ms):
    """原版 CSS ease-in-out；入场仍沿用原有时钟及曲线。"""
    return _EXIT_EASING.valueForProgress(max(0, min(1, elapsed_ms / EXIT_DURATION_MS)))
