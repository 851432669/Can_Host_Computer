"""发行 EXE 自检门禁：只运行本工具刚构建的固定路径，不用于执行来源不明的程序。"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from .config import ROOT, PROJECTS, RELEASE_AUTHOR
from .integrity import file_hash
from .test_environment import isolated_test_environment

CHECK_MARKER = "CAN_SECURITY_SELF_CHECK_V1"
TIMEOUT_SECONDS = 60


@contextmanager
def _quiet_crash_dialogs():
    """仅当前发布进程临时设置子进程继承模式，崩溃仍以非零码失败，不改系统配置。"""
    previous = None
    if os.name == "nt":
        import ctypes
        previous = ctypes.windll.kernel32.SetErrorMode(0x8003)
    try:
        yield
    finally:
        if previous is not None:
            ctypes.windll.kernel32.SetErrorMode(previous)


def _run(executable, argument, environment):
    """超时仅终止本次创建的进程树；记录有限输出，不登录、不打开设备。"""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with tempfile.TemporaryFile() as stream:
        with _quiet_crash_dialogs():
            process = subprocess.Popen([str(executable), argument], cwd=executable.parent,
                env=environment, stdout=stream, stderr=subprocess.STDOUT, creationflags=flags)
        try:
            code = process.wait(timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as exc:
            if os.name == "nt" and process.poll() is None:
                # PyInstaller 单文件包含父/子进程，只结束本工具刚创建的 PID 树。
                killer = Path(environment["SystemRoot"]) / "System32/taskkill.exe"
                subprocess.run([str(killer), "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=flags, timeout=10, check=False)
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
            raise ValueError("发行 EXE 自检超时，已停止本次检查，禁止发布") from exc
        stream.seek(0)
        output = stream.read(16385)
    if len(output) > 16384:
        raise ValueError("发行 EXE 自检输出异常，禁止发布")
    try:
        text = output.decode("utf-8")
    except UnicodeDecodeError:
        text = output.decode("mbcs" if os.name == "nt" else "utf-8", errors="replace")
    if code:
        raise ValueError(f"发行 EXE 自检失败，退出码 {code}，禁止发布")
    return {"argument": argument, "exit_code": code, "output": text.strip()}


def expected_executable(product, version):
    """限定本版本正式 dist 路径，拒绝外部可执行文件或符号链接替代物。"""
    directory, name, _ = PROJECTS[product]
    return ROOT / directory / "dist" / f"{name}_v{version}.exe"


def smoke_product(product, executable, version):
    """builder/finalize 共用；同时核对运行版本、原生/Qt自检标识和前后文件哈希。"""
    executable = Path(executable)
    expected = expected_executable(product, version)
    if (executable != expected or not executable.is_file() or executable.is_symlink()
            or executable.resolve() != expected.absolute()):
        raise ValueError("发行 EXE 路径无效，禁止执行")
    before, started = file_hash(executable), time.monotonic()
    with isolated_test_environment() as environment:
        for key in tuple(environment):
            if key.startswith(("QT_", "QML", "_PYI_")) or key in (
                    "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "CAN_NATIVE_MANIFEST"):
                environment.pop(key, None)
        system = Path(environment.get("SystemRoot", "C:/Windows"))
        environment["SystemRoot"] = str(system)
        environment["PATH"] = os.pathsep.join(map(str, (system / "System32", system)))
        environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        version_result = _run(executable, "--version", environment)
        if version_result["output"] != version:
            raise ValueError("发行 EXE 运行版本不一致，禁止发布")
        argument = "--check-startup" if product == "viewer" else "--check-security-components"
        check_result = _run(executable, argument, environment)
        marker = f"{CHECK_MARKER}:{product}:{version}"
        if marker not in check_result["output"].splitlines():
            raise ValueError("发行 EXE 缺少本产品本版本的自检成功标识，禁止发布")
    if file_hash(executable) != before:
        raise ValueError("自检过程中发行 EXE 发生变化，禁止发布")
    report = {"format": CHECK_MARKER, "author": RELEASE_AUTHOR, "product": product, "version": version,
        "path": executable.relative_to(ROOT).as_posix(), "sha256": before,
        "seconds": round(time.monotonic()-started, 3), "checks": [version_result, check_result]}
    destination = ROOT / "build" / f"smoke-{product}_v{version}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("发行 EXE 自检通过：" + product, flush=True)
    return report


def validate_release_products(executables, version):
    """打标签前重新执行三款实际 EXE；不信任旧成功日志，也不允许漏检或重复产品。"""
    from .builder import verify_exe
    expected = [expected_executable(product, version) for product in PROJECTS]
    if len(executables) != len(expected) or set(map(Path, executables)) != set(expected):
        raise ValueError("正式发布必须包含三款本版本 EXE，禁止打标签")
    reports = []
    for product, executable in zip(PROJECTS, expected):
        verify_exe(executable, version)
        reports.append(smoke_product(product, executable, version))
    return reports
