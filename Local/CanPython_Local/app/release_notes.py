"""软件更新记录读取层：只读取随 EXE 发布的日志，不请求网络或访问烧录数据库。"""
from dataclasses import dataclass
from pathlib import Path
import re
import sys


@dataclass(frozen=True)
class ReleaseNote:
    """向界面提供不可变记录；软件版本不等同于 STM32 App 固件版本。"""
    version: str
    date: str
    changes: tuple[str, ...]


def parse_release_notes(text: str) -> tuple[ReleaseNote, ...]:
    """解析根目录 CHANGELOG 的版本标题和条目，忽略无关标题并按版本倒序排列。"""
    releases, version, date, changes = [], "", "", []
    for line in text.splitlines():
        match = re.fullmatch(r"##\s+(\d+\.\d+\.\d+)\s+[—–-]\s+(\d{4}-\d{2}-\d{2})\s*", line)
        if match:
            if version:
                releases.append(ReleaseNote(version, date, tuple(changes)))
            version, date, changes = *match.groups(), []
        elif version and line.startswith("- "):
            changes.append(line[2:].strip())
        elif version and changes and line[:1].isspace() and line.strip():
            changes[-1] += " " + line.strip()
    if version:
        releases.append(ReleaseNote(version, date, tuple(changes)))
    return tuple(sorted(releases, key=lambda item: tuple(map(int, item.version.split("."))),
                        reverse=True))


def release_notes_path() -> Path:
    """源码读取统一 CHANGELOG；打包后仅读取内置副本，用户不需额外携带文件。"""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "release/CHANGELOG.md"
    return Path(__file__).resolve().parents[3] / "CHANGELOG.md"


def load_release_notes() -> tuple[ReleaseNote, ...]:
    """窗口请求时读取小体积文本；缺失或损坏时返回空状态，不影响 CAN 与烧录。"""
    try:
        return parse_release_notes(release_notes_path().read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError):
        return ()
