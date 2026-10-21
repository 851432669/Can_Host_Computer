"""Cloud 登录背景的兼容入口，绘制及插值实现位于独立模块。"""

from .gradient_mesh import animation_timing
from .widgets.animated_background import AnimatedGradientWidget

__all__ = ["AnimatedGradientWidget", "animation_timing"]
