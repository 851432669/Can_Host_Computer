"""Deterministic PyInstaller filtering for the Windows Local release."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar


Entry = TypeVar("Entry", bound=tuple)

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
    for entry in entries:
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
