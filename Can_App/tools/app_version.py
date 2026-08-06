"""App A/B独立版本管理和C头文件生成工具。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "app_versions.json"
HEADER_PATH = ROOT / "Core" / "Inc" / "app_version_generated.h"
VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def write_text_if_changed(path: Path, content: str) -> bool:
    """仅内容变化时写文件，避免Keil每次构建都弹出重新加载提示。"""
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


def load_versions() -> dict[str, tuple[int, int, int]]:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {slot: parse_version(str(data[slot])) for slot in ("A", "B")}


def save_versions(versions: dict[str, tuple[int, int, int]]) -> None:
    data = {slot: ".".join(map(str, versions[slot])) for slot in ("A", "B")}
    write_text_if_changed(CONFIG_PATH, json.dumps(data, indent=2) + "\n")


def version_defines(prefix: str, version: tuple[int, int, int]) -> str:
    major, minor, patch = version
    code = major * 1_000_000 + minor * 1_000 + patch
    return "\n".join((
        f"#define APP_VERSION_MAJOR {major}U",
        f"#define APP_VERSION_MINOR {minor}U",
        f"#define APP_VERSION_PATCH {patch}U",
        f"#define APP_VERSION_CODE  {code}U",
        f'#define APP_VERSION_TEXT  "{major}.{minor}.{patch}"',
        f'#define APP_VERSION_SLOT  "{prefix}"',
    ))


def generate(versions: dict[str, tuple[int, int, int]]) -> None:
    content = f"""#ifndef APP_VERSION_GENERATED_H
#define APP_VERSION_GENERATED_H

/* 此文件由 tools/app_version.py 生成，请勿手工修改。 */
#if defined(APP_SLOT_A)
{version_defines("A", versions["A"])}
#elif defined(APP_SLOT_B)
{version_defines("B", versions["B"])}
#else
#error \"APP_SLOT_A or APP_SLOT_B must be defined\"
#endif

#endif /* APP_VERSION_GENERATED_H */
"""
    write_text_if_changed(HEADER_PATH, content)


def main() -> None:
    parser = argparse.ArgumentParser(description="App A/B版本管理")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("show")
    subparsers.add_parser("generate")
    set_parser = subparsers.add_parser("set")
    set_parser.add_argument("slot", choices=("A", "B"), type=str.upper)
    set_parser.add_argument("version")
    bump_parser = subparsers.add_parser("bump")
    bump_parser.add_argument("slot", choices=("A", "B"), type=str.upper)
    bump_parser.add_argument("part", choices=("major", "minor", "patch"))
    args = parser.parse_args()

    versions = load_versions()
    if args.command == "set":
        versions[args.slot] = parse_version(args.version)
        save_versions(versions)
    elif args.command == "bump":
        major, minor, patch = versions[args.slot]
        if args.part == "major":
            versions[args.slot] = (major + 1, 0, 0)
        elif args.part == "minor":
            versions[args.slot] = (major, minor + 1, 0)
        else:
            versions[args.slot] = (major, minor, patch + 1)
        save_versions(versions)
    if args.command != "show":
        generate(versions)
    print(f"App A版本：{'.'.join(map(str, versions['A']))}")
    print(f"App B版本：{'.'.join(map(str, versions['B']))}")


if __name__ == "__main__":
    main()
