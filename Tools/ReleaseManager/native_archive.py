"""发行校验层检查真实 EXE：敏感模块必须是扩展，禁止同名 Python 字节码残留。"""
import hashlib
import json
from .native_profile import PROFILES


def verify_native_archive(archive, product):
    """PE/运行版本校验后调用；不执行应用，不读取任何用户密钥或账号数据库。"""
    if not PROFILES[product]:
        return 0
    names = {name.replace("\\", "/"): name for name in archive.toc}
    resource = names.get("app/native_profile.json")
    if resource is None:
        raise ValueError("EXE 缺少原生安全配置")
    profile = json.loads(archive.extract(resource))
    entries = profile["modules"]
    expected = set(PROFILES[product])
    if (profile.get("format") != "CAN_NATIVE_PROFILE_V1" or profile.get("product") != product
            or len(entries) != len(expected) or {e["module"] for e in entries} != expected):
        raise ValueError("EXE 原生白名单不完整")
    pyz_name = next(name for name in archive.toc if name.endswith(".pyz"))
    bytecode_names = archive.open_embedded_archive(pyz_name).toc
    if expected.intersection(bytecode_names):
        raise ValueError("EXE 残留敏感模块的 Python 字节码")
    for entry in entries:
        target = entry["target"]
        if not target.endswith(".pyd") or target not in names:
            raise ValueError("EXE 缺少敏感原生模块：" + entry["module"])
        if hashlib.sha256(archive.extract(names[target])).hexdigest() != entry["sha256"]:
            raise ValueError("EXE 原生模块哈希不一致")
        stem = entry["module"].replace(".", "/")
        if any(stem + suffix in names for suffix in (".py", ".pyc")):
            raise ValueError("EXE 数据资源残留敏感源码或字节码")
    return len(entries)
