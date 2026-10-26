"""发行 EXE 自检门禁：只运行本工具刚构建的固定路径，不用于执行来源不明的程序。"""
import json
import os
import re
from pathlib import Path
import time
from .config import ROOT, PROJECTS, RELEASE_AUTHOR
from .integrity import file_hash
from .test_environment import isolated_test_environment
from .smoke_process import run_check as _run, SmokeFailure

CHECK_MARKER = "CAN_SECURITY_SELF_CHECK_V1"


def _version_value(output, expected):
    """版本是一个独立ASCII字段；附带诊断保留，缺失/重复/冲突版本一律拒绝。"""
    values = ([line for line in output.splitlines()
               if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", line)]
              if isinstance(output, str) else [])
    if values != [expected]:
        raise ValueError("发行 EXE 运行版本字段缺失、重复或不一致，禁止发布")
    return values[0]


def _report(product, executable, version, before, started, checks, status, error=""):
    """成功与失败都保留有界原始结果；供追溯而非替代最终实际EXE复验。"""
    report = {"format": CHECK_MARKER, "author": RELEASE_AUTHOR, "product": product,
        "version": version, "path": executable.relative_to(ROOT).as_posix(), "sha256": before,
        "seconds": round(time.monotonic()-started, 3), "checks": checks, "status": status,
        "error": error}
    destination = ROOT / "build" / f"smoke-{product}_v{version}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return report, destination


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
    checks = []
    try:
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
            checks.append(version_result)
            version_result["version_value"] = _version_value(version_result["output"], version)
            argument = "--check-startup" if product == "viewer" else "--check-security-components"
            check_result = _run(executable, argument, environment)
            checks.append(check_result)
            marker = f"{CHECK_MARKER}:{product}:{version}"
            if marker not in check_result["output"].splitlines():
                raise ValueError("发行 EXE 缺少本产品本版本的自检成功标识，禁止发布")
        if file_hash(executable) != before:
            raise ValueError("自检过程中发行 EXE 发生变化，禁止发布")
    except (ValueError, OSError) as exc:
        if isinstance(exc, SmokeFailure):
            checks.append(exc.result)
        _, destination = _report(product, executable, version, before, started, checks, "failed", str(exc))
        raise ValueError(str(exc)+"；诊断记录："+str(destination)) from exc
    report, _ = _report(product, executable, version, before, started, checks, "passed")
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
