"""回归进程环境：发行检查不读取或覆盖维护人的真实账号、许可证及本地审计数据。"""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile


@contextmanager
def isolated_test_environment():
    """CLI/builder 在启动测试子进程前调用；保留当前Windows身份以支持真实DPAPI测试。"""
    with tempfile.TemporaryDirectory(prefix="can-regression-") as folder:
        root = Path(folder)
        yield dict(os.environ, LOCALAPPDATA=str(root / "local"), APPDATA=str(root / "roaming"),
                   CAN_UPGRADE_DATA_DIR=str(root / "data"), QT_QPA_PLATFORM="offscreen",
                   PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
