"""纯版本规则与配置同步；不读写 STM32 固件版本。"""
import json
import re
from .config import ROOT, runtime_paths, RELEASE_AUTHOR


def parse_version(value):
    """仅接受三段非负整数，限制到 Windows 版本资源可表达的 0..65535。"""
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value):
        raise ValueError("软件版本必须为 主版本.次版本.修订号，例如 1.0.0")
    parts = tuple(map(int, value.split(".")))
    if max(parts) > 65535:
        raise ValueError("Windows 每段版本号不能超过 65535")
    return parts


def current_version():
    """读取中央版本；所有构建入口均使用此处校验。"""
    value = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    parse_version(value)
    return value


def bumped(value, kind):
    """修复加尾数，小功能加中位，大更新加首位；低位清零。"""
    parts = list(parse_version(value))
    index = {"major": 0, "minor": 1, "patch": 2}[kind]
    parts[index] += 1
    parts[index + 1:] = [0] * (2 - index)
    result = ".".join(map(str, parts))
    parse_version(result)
    return result


def assert_consistent():
    """阻止中央版本与内置运行版本不一致的 EXE 被打包。"""
    version = current_version()
    for path in runtime_paths():
        release = json.loads(path.read_text(encoding="utf-8"))
        if release["version"] != version or release.get("author") != RELEASE_AUTHOR:
            raise ValueError(f"运行时版本未同步：{path}")
    return version
