"""Deterministic PyInstaller filtering for the Windows Local release."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar


Entry = TypeVar("Entry", bound=tuple)


def prune_windows_platform_dlls(entries):
    """供spec排除外来Windows ICU及API兼容桩，避免Qt加载同名错误导出。

    上层：prune_pyinstaller_entries；下层：Analysis条目；保留应用及ZLG目录。
    """
    kept = []
    for entry in entries:
        name = str(entry[0]).replace("\\", "/").lower()
        system_icu = name in {"icuuc.dll", "icuin.dll", "icudt.dll", "icudt78.dll"}
        system_shim = "/" not in name and name.startswith(("api-ms-win-", "ext-ms-win-"))
        if not system_icu and not system_shim:
            kept.append(entry)
    return kept

_DROP_EXACT = {
    "PyQt6/Qt6/bin/opengl32sw.dll",
    "PyQt6/Qt6/plugins/generic/qtuiotouchplugin.dll",
    "PyQt6/Qt6/plugins/iconengines/qsvgicon.dll",
    "PyQt6/Qt6/plugins/platforms/qminimal.dll",
    "PyQt6/Qt6/plugins/platforms/qoffscreen.dll",
    "Qt6Network.dll",
    "Qt6Pdf.dll",
    "Qt6Svg.dll",
}
_KEEP_IMAGE_PLUGINS = {"qico.dll"}


def prune_pyinstaller_entries(entries: Iterable[Entry]) -> list[Entry]:
    """Remove Qt assets unused by the PNG/ICO-only Windows desktop UI.

    Application data and vendor CAN runtime files are intentionally outside all
    drop rules, so the filter cannot remove authorization or ZLG resources.
    """
    kept: list[Entry] = []
    for entry in prune_windows_platform_dlls(entries):
        name = str(entry[0]).replace("\\", "/")
        if name in _DROP_EXACT:
            continue
        if name.startswith("PyQt6/Qt6/translations/"):
            continue
        image_prefix = "PyQt6/Qt6/plugins/imageformats/"
        if name.startswith(image_prefix) and name.removeprefix(image_prefix) not in _KEEP_IMAGE_PLUGINS:
            continue
        kept.append(entry)
    return kept
