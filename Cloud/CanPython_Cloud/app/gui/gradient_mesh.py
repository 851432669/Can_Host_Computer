"""只保存背景颜色的渐变网格；不依赖浏览器、视频解码或 NumPy。"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import logging
import math

from .resources import gui_asset_path


def animation_timing(refresh_rate: float) -> tuple[int, int]:
    """供背景控件根据屏幕刷新率配置 60–144 FPS 的绘制定时器。"""
    if not math.isfinite(refresh_rate) or refresh_rate <= 0:
        refresh_rate = 60.0
    target_fps = min(144, max(60, round(refresh_rate)))
    return target_fps, max(1, round(1000 / target_fps))


def _cubic(a: int, b: int, c: int, d: int, fraction: float) -> float:
    """对相邻四个采样时刻插值，避免每半秒出现一次颜色突变。"""
    return .5 * (2 * b + (-a + c) * fraction
                 + (2 * a - 5 * b + 4 * c - d) * fraction ** 2
                 + (-a + 3 * b - 3 * c + d) * fraction ** 3)


@dataclass(frozen=True)
class GradientMesh:
    """颜色采样的纯数据层，由背景控件调用以生成小尺寸 RGBA 图像。"""

    width: int
    height: int
    step: float
    duration: float
    frames: tuple[tuple[int, ...], ...]

    @property
    def cycle_seconds(self) -> float:
        """采样结束后增加一秒平滑过渡；不代表 QQ 原动画的实际周期。"""
        return self.duration + 1.0

    def rgba_at(self, elapsed_seconds: float) -> bytes:
        """返回颜色控制点；空间放大由 Qt 双线性采样处理。"""
        time = elapsed_seconds % self.cycle_seconds
        if time > self.duration:
            blend = time - self.duration
            a, b = self.frames[-1], self.frames[0]
            values = [left * (1.0 - blend) + right * blend
                      for left, right in zip(a, b)]
        else:
            index = min(len(self.frames) - 2, int(time / self.step))
            blend = time / self.step - index
            a = self.frames[max(0, index - 1)]
            b, c = self.frames[index:index + 2]
            d = self.frames[min(len(self.frames) - 1, index + 2)]
            values = [_cubic(*samples, blend) for samples in zip(a, b, c, d)]
        rgba = bytearray(self.width * self.height * 4)
        for node in range(self.width * self.height):
            rgba[node * 4] = round(max(216, min(255, values[node * 2])))
            rgba[node * 4 + 1] = round(max(240, min(255, values[node * 2 + 1])))
            rgba[node * 4 + 2:node * 4 + 4] = b'\xff\xff'
        return bytes(rgba)


@lru_cache(maxsize=1)
def load_gradient_mesh() -> GradientMesh:
    """源码和单文件 EXE 共用资源入口；缺失装饰资源时仍允许操作上位机。"""
    try:
        data = json.loads(gui_asset_path('qq_background_mesh.json').read_text(encoding='utf-8'))
        width, height = int(data['width']), int(data['height'])
        step, duration = float(data['step']), float(data['duration'])
        frames = tuple(tuple(frame) for frame in data['frames'])
        if not (2 <= width <= 32 and 2 <= height <= 32
                and math.isfinite(step) and step > 0
                and math.isfinite(duration) and duration > 0
                and 2 <= len(frames) <= 256
                and math.isclose(duration, (len(frames) - 1) * step)):
            raise ValueError('Invalid gradient mesh dimensions or timing')
        if any(len(frame) != width * height * 2
               or any(type(value) is not int or not 0 <= value <= 255 for value in frame)
               for frame in frames):
            raise ValueError('Invalid gradient mesh color values')
        return GradientMesh(width, height, step, duration, frames)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        logging.getLogger(__name__).warning('背景资源不可用，使用静态浅色背景：%s', exc)
        colors = (234, 248, 255, 253, 223, 244, 245, 247)
        return GradientMesh(2, 2, 1.0, 1.0, (colors, colors))
