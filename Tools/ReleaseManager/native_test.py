"""原生模块回归入口：在独立进程覆盖指定 import，运行真实客户端全量测试。"""
import importlib.abc
import importlib.util
from pathlib import Path
import sys
import unittest
from .config import ROOT, PROJECTS
from .native_packaging import load_profile


class NativeFinder(importlib.abc.MetaPathFinder):
    """只接管显式白名单的原生模块，不改源码目录，不产生同名 .pyd 混杂文件。"""
    def __init__(self, entries):
        """上层传入已经核对哈希的编译配置。"""
        self.paths = {entry["module"]: ROOT / entry["binary"] for entry in entries}

    def find_spec(self, fullname, path=None, target=None):
        """正常包发现后，仅为编译模块提供扩展 spec，其他 import 交回 Python。"""
        binary = self.paths.get(fullname)
        return importlib.util.spec_from_file_location(fullname, binary) if binary else None


def run(product, *, profile_path=None):
    """子进程调用；原生模块先加载并确认，再运行原有同一套测试。"""
    if sys.platform == "win32":
        import ctypes
        # 仅当前试点子进程不弹系统崩溃框；失败仍以非零退出码和日志报告，不改系统设置。
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    profile = load_profile(profile_path or ROOT / "build/native" / product / "profile.json", product)
    project = ROOT / PROJECTS[product][0]
    sys.path.insert(0, str(project))
    sys.meta_path.insert(0, NativeFinder(profile["modules"]))
    for entry in profile["modules"]:
        print("加载原生模块：" + entry["module"], flush=True)
        module = __import__(entry["module"], fromlist=["__compiled__"])
        if getattr(module, "__compiled__", None) is None:
            raise ValueError("未真正载入原生模块：" + entry["module"])
    suite = unittest.defaultTestLoader.discover(str(project / "tests"), top_level_dir=str(project))
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1]))
