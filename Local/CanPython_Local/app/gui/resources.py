"""GUI资源路径；源码和PyInstaller单文件使用同一入口。"""

from __future__ import annotations

import sys
from pathlib import Path


def icon_path(name: str) -> Path:
    """处理icon path对应的业务流程。"""
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return bundle_root / "icons" / name


def gui_asset_path(name: str) -> Path:
    """返回 GUI 动画等资源路径，与 PyInstaller 中的数据目录保持一致。"""
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return bundle_root / "app" / "gui" / "assets" / name
