"""spec 层替换纯 Python 模块；保留原 Analysis 依赖图，拒绝残留源码/字节码旁路。"""
import json
from pathlib import Path
import sys
from .config import ROOT, PROJECTS
from .integrity import file_hash
from .native_profile import PROFILES


def load_profile(path, product):
    """构建/spec 共用：核对白名单、ABI、源码及二进制哈希，拒绝陈旧编译结果。"""
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = profile["modules"]
    if (profile.get("format") != "CAN_NATIVE_PROFILE_V1" or profile.get("product") != product
            or profile.get("python_cache_tag") != sys.implementation.cache_tag
            or len(entries) != len(PROFILES[product])
            or {entry["module"] for entry in entries} != set(PROFILES[product])):
        raise ValueError("原生配置白名单或 Python ABI 不一致")
    for entry in entries:
        module = entry["module"]
        source = ROOT / PROJECTS[product][0] / (module.replace(".", "/") + ".py")
        binary = ROOT / entry["binary"]
        expected = module.rsplit(".", 1)[0].replace(".", "/") + "/" + binary.name
        if (not binary.resolve().is_relative_to((ROOT / "build/native" / product).resolve())
                or entry["target"] != expected or binary.suffix != ".pyd"
                or file_hash(binary) != entry["sha256"]
                or file_hash(source) != entry["source_sha256"]):
            raise ValueError("原生模块路径/哈希或对应源码不一致：" + module)
    return profile


def seal_analysis(analysis, product, manifest):
    """Local/Cloud spec 调用；编译结果替换同名 pure 条目，打入只含哈希的运行配置。"""
    if not manifest:
        raise ValueError("正式客户端构建必须先编译原生模块，禁止静默退回纯 Python")
    profile = load_profile(manifest, product)
    names = set(PROFILES[product])
    if not names.issubset({entry[0] for entry in analysis.pure}):
        raise ValueError("Analysis 缺少应替换的敏感模块")
    analysis.pure = [entry for entry in analysis.pure if entry[0] not in names]
    analysis.binaries += [(entry["target"], str(ROOT / entry["binary"]), "EXTENSION")
                          for entry in profile["modules"]]
    analysis.datas += [("app/native_profile.json", str(manifest), "DATA")]
