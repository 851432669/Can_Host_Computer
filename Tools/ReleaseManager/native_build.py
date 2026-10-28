"""构建层原生试点：Nuitka 模块模式 + Zig，所有产物/缓存仅写根 build。"""
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
from .config import ROOT, PROJECTS
from .integrity import file_hash
from .native_profile import PROFILES, TOOL_VERSIONS
from .native_constants import verify_embedded_constants


def tool_environment():
    """CLI/发布构建调用；优先隔离工具链，不修改全局 Python 或系统 PATH。"""
    directory = ROOT / "build/native-toolchain-stable"
    for name, version in TOOL_VERSIONS.items():
        try:
            distribution = next(d for d in importlib.metadata.distributions(path=[str(directory)])
                                if d.metadata["Name"].lower() == name)
        except StopIteration as exc:
            raise ValueError("缺少隔离原生工具链，请按 RELEASING.md 安装到 build/native-toolchain-stable") from exc
        if distribution.version != version:
            raise ValueError(f"原生工具链 {name} 必须为 {version}")
    compiler = directory / "ziglang/zig.exe"
    if sys.platform != "win32" or not compiler.is_file():
        raise ValueError("当前原生构建试点仅支持 Windows x64 和 Zig 隔离工具链")
    environment = os.environ.copy()
    environment.update(PYTHONPATH=str(directory), PYTHONUTF8="1",
                       NUITKA_CACHE_DIR=str(ROOT / "build/native-cache/nuitka-4.3.1-zig-0.15.2"))
    environment["PATH"] = str(compiler.parent) + os.pathsep + environment.get("PATH", "")
    return environment


def compile_product(product, *, output_directory=None):
    """构建/试点入口；每次重编译当前源码，不复用未经核对的旧二进制。"""
    modules = PROFILES[product]
    if not modules:
        return None
    environment = tool_environment()
    source_root = ROOT / PROJECTS[product][0]
    base = ROOT / "build/native" / product
    output = Path(output_directory) if output_directory is not None else base
    if not output.resolve().is_relative_to(base.resolve()):
        raise ValueError("原生测试产物必须位于当前产品的 build/native 目录内")
    entries = []
    for module in modules:
        source = source_root / (module.replace(".", "/") + ".py")
        source_digest = file_hash(source)
        # 每模块/源码指纹独享编译缓存；C23 #embed 内容不能被其他模块的同名C文件缓存替代。
        cache = ROOT / "build/native-cache-isolated" / product / module / source_digest
        module_environment = dict(environment, NUITKA_CACHE_DIR=str(cache / "nuitka"),
                                  ZIG_GLOBAL_CACHE_DIR=str(cache / "zig-global"),
                                  ZIG_LOCAL_CACHE_DIR=str(cache / "zig-local"))
        directory = output / module.replace(".", "/")
        directory.mkdir(parents=True, exist_ok=True)
        log = directory / "compile.log"
        with log.open("w", encoding="utf-8") as stream:
            subprocess.run([sys.executable, "-m", "nuitka", "--mode=module", "--zig",
                "--nofollow-imports", "--no-pyi-file", "--disable-ccache",
                "--output-dir=" + str(directory), str(source)], cwd=ROOT,
                env=module_environment, stdout=stream, stderr=subprocess.STDOUT, check=True)
        binaries = list(directory.glob(module.rsplit(".", 1)[-1] + ".*.pyd"))
        if len(binaries) != 1 or file_hash(source) != source_digest:
            raise ValueError("原生输出不唯一或编译过程中源码改变：" + module)
        binary = binaries[0]
        constants_digest = verify_embedded_constants(binary, directory / (binary.name.split(".")[0] + ".build"))
        # Nuitka 的 __file__/__spec__ 均可能为虚拟 .py 路径，发行校验以此清单为准。
        target = module.rsplit(".", 1)[0].replace(".", "/") + "/" + binary.name
        entries.append({"module": module, "source_sha256": source_digest,
                        "binary": binary.relative_to(ROOT).as_posix(), "target": target,
                        "sha256": file_hash(binary), "constants_sha256": constants_digest})
        print("原生模块已编译：" + module, flush=True)
    profile = {"format": "CAN_NATIVE_PROFILE_V1", "product": product,
               "python_cache_tag": sys.implementation.cache_tag,
               "toolchain": TOOL_VERSIONS, "modules": entries}
    manifest = output / "profile.json"
    manifest.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
