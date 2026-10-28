"""发布包原生试点自检；入口在创建界面/读取账号前调用，不是不可绕过的硬件信任根。"""
import hashlib
import importlib
import json
from pathlib import Path
import sys

COMMON = ("app.security.operation_policy", "app.security.firmware_keys",
          "app.security.authorization_time")
PROFILES = {
    "local": COMMON + ("app.auth.signed_account", "app.auth.operation_auth", "app.auth.account_grant",
                        "app.auth.legacy_grant"),
    "cloud": COMMON + ("app.cloud_auth.state_validation", "app.cloud_auth.operation_auth",
                        "app.cloud_auth.crypto", "app.cloud_auth.machine_key_storage",
                        "app.cloud_auth.account_license"),
}


def verify_native_runtime(product, *, root=None):
    """仅冻结发行包强制启用；源码开发保持可调试，错误时不退回 Python 实现。"""
    if root is None and not getattr(sys, "frozen", False):
        return
    root = Path(root or sys._MEIPASS).resolve()
    try:
        profile = json.loads((root / "app/native_profile.json").read_text(encoding="utf-8"))
        entries = profile["modules"]
        if (profile.get("format") != "CAN_NATIVE_PROFILE_V1" or profile.get("product") != product
                or profile.get("python_cache_tag") != sys.implementation.cache_tag
                or len(entries) != len(PROFILES[product])
                or {entry["module"] for entry in entries} != set(PROFILES[product])):
            raise ValueError("原生配置不完整")
        for entry in entries:
            name = entry["module"]
            expected_parent = name.rsplit(".", 1)[0].replace(".", "/")
            target = Path(entry["target"])
            expected_leaf = name.rsplit(".", 1)[-1] + "."
            binary = root / target
            if (target.parent.as_posix() != expected_parent or target.suffix != ".pyd"
                    or not target.name.startswith(expected_leaf)
                    or not binary.resolve().is_relative_to(root) or binary.is_symlink()):
                raise ValueError("原生模块路径不一致")
            with binary.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
                    raise ValueError("原生模块已损坏")
            module = importlib.import_module(name)
            # Nuitka 使用虚拟 .py 路径和自定义 loader，不能按 __file__ 后缀误判。
            if getattr(module, "__compiled__", None) is None:
                raise ValueError("敏感模块未以原生形式加载")
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        raise RuntimeError("软件安全组件不完整或被修改，请重新下载正式安装文件；未执行设备操作") from exc
