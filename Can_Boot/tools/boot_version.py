"""Bootloader版本管理和C头文件生成工具。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "boot_version.json"
HEADER_PATH = ROOT / "Core" / "Inc" / "boot_version_generated.h"
VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def write_text_if_changed(path: Path, content: str) -> bool:
    """仅内容变化时写文件，避免Keil误报外部文件反复变更。"""
    try:
        if path.read_text(encoding="utf-8") == content:
            return False
    except OSError:
        pass
    path.write_text(content, encoding="utf-8")
    return True


def parse_version(text: str) -> tuple[int, int, int]:
    match = VERSION_PATTERN.fullmatch(text.strip())
    if not match:
        raise ValueError("版本格式必须为 major.minor.patch，例如 1.2.3")
    values = tuple(int(value) for value in match.groups())
    if values[1] > 999 or values[2] > 999:
        raise ValueError("minor和patch必须在0..999范围内")
    return values


def load_version() -> tuple[int, int, int]:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return parse_version(str(data["version"]))


def save_version(version: tuple[int, int, int]) -> None:
    content = json.dumps({"version": ".".join(map(str, version))}, indent=2) + "\n"
    write_text_if_changed(CONFIG_PATH, content)


def generate(version: tuple[int, int, int]) -> None:
    major, minor, patch = version
    code = major * 1_000_000 + minor * 1_000 + patch
    content = f"""#ifndef BOOT_VERSION_GENERATED_H
#define BOOT_VERSION_GENERATED_H

/* 此文件由 tools/boot_version.py 生成，请勿手工修改。 */
#define BOOT_VERSION_MAJOR {major}U
#define BOOT_VERSION_MINOR {minor}U
#define BOOT_VERSION_PATCH {patch}U
#define BOOT_VERSION_CODE  {code}U
#define BOOT_VERSION_TEXT  \"{major}.{minor}.{patch}\"

#endif /* BOOT_VERSION_GENERATED_H */
"""
    write_text_if_changed(HEADER_PATH, content)


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootloader版本管理")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("show")
    subparsers.add_parser("generate")
    set_parser = subparsers.add_parser("set")
    set_parser.add_argument("version")
    bump_parser = subparsers.add_parser("bump")
    bump_parser.add_argument("part", choices=("major", "minor", "patch"))
    args = parser.parse_args()

    version = load_version()
    if args.command == "set":
        version = parse_version(args.version)
        save_version(version)
    elif args.command == "bump":
        major, minor, patch = version
        if args.part == "major":
            version = (major + 1, 0, 0)
        elif args.part == "minor":
            version = (major, minor + 1, 0)
        else:
            version = (major, minor, patch + 1)
        save_version(version)
    if args.command != "show":
        generate(version)
    print("Bootloader版本：" + ".".join(map(str, version)))


if __name__ == "__main__":
    main()
