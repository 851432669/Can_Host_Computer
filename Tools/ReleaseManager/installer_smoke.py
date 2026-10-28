"""测试安装器真实安装/启动/卸载；只在根build内操作，不写真实菜单或注册表。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import uuid
from .config import ROOT, PROJECTS
from .builder import verify_exe
from .package_smoke import CHECK_MARKER, _version_value
from .smoke_process import run_check
from .test_environment import isolated_test_environment


def smoke_installer(product, candidate):
    if product != "viewer":
        raise ValueError("仅签发/日志工具需要安装包验收")
    candidate = Path(candidate).resolve()
    if not candidate.is_relative_to((ROOT / "build").resolve()):
        raise ValueError("安装器自检只接受根build内候选包")
    report_path = candidate / "installers" / (product + "-installer-checks.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    installer = Path(report["path"]).resolve()
    if installer.parent != report_path.parent or hashlib.sha256(installer.read_bytes()).hexdigest() != report["sha256"]:
        raise ValueError("安装器路径或哈希不匹配")
    base = (ROOT / "build/installer-smoke").resolve()
    target_root = base / uuid.uuid4().hex
    if not target_root.resolve().is_relative_to(base) or target_root.exists():
        raise ValueError("自检隔离目录无效")
    target_root.mkdir(parents=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    report["installation_smoke"] = {"status": "running", "root": str(target_root),
        "real_registry_or_start_menu_modified": False}
    try:
        subprocess.run([str(installer), "/S", "/TESTROOT=" + str(target_root)], cwd=installer.parent,
            creationflags=flags, timeout=90, check=True)
        installed = target_root / product
        executable = installed / f"{PROJECTS[product][1]}_v{report['version']}.exe"
        if not (installed / "test-install.marker").is_file():
            raise ValueError("安装器未进入隔离模式，停止后续检查")
        if hashlib.sha256(executable.read_bytes()).hexdigest() != report["source_exe_sha256"]:
            raise ValueError("安装后EXE与候选源不一致")
        verify_exe(executable, report["version"])
        with isolated_test_environment() as env:
            for key in tuple(env):
                if key.startswith(("QT_", "QML", "_PYI_")) or key in ("PYTHONPATH", "PYTHONHOME", "CAN_NATIVE_MANIFEST"):
                    env.pop(key, None)
            system = Path(env.get("SystemRoot", "C:/Windows"))
            env["PATH"] = os.pathsep.join(map(str, [system / "System32", system]))
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            version = run_check(executable, "--version", env)
            _version_value(version["output"], report["version"])
            check = run_check(executable, "--check-startup" if product == "viewer" else "--check-security-components", env)
            if f"{CHECK_MARKER}:{product}:{report['version']}" not in check["output"].splitlines():
                raise ValueError("安装后的程序没有通过安全/启动自检")
        # 实际验证与程序并列的加密DB及备份被保留，而不是只检查data子目录。
        from sqlcipher3 import dbapi2
        retained = installed / "issued_authorizations.db"
        db = dbapi2.connect(retained)
        try:
            db.execute("PRAGMA key=\"x'" + os.urandom(32).hex() + "'\"")
            db.execute("CREATE TABLE retention_test(value TEXT)")
            db.execute("INSERT INTO retention_test VALUES('synthetic user data')")
            db.commit()
        finally:
            db.close()
        preserved = retained.read_bytes()
        backup = installed / "backups/issued_authorizations.latest.db"
        backup.parent.mkdir()
        backup.write_bytes(preserved)
        subprocess.run([str(installed / "Uninstall.exe"), "/S"], cwd=installed,
            creationflags=flags, timeout=60, check=True)
        deadline = time.monotonic() + 30
        while executable.exists() and time.monotonic() < deadline:
            time.sleep(0.2)
        if executable.exists() or retained.read_bytes() != preserved or backup.read_bytes() != preserved:
            raise ValueError("卸载未移除程序，或未保留数据")
        report["installation_smoke"].update(status="passed", installed_exe_hash="matched",
            program_checks=[version, check], uninstall_retains_data=True, database_beside_executable=True)
    except Exception as exc:
        report["installation_smoke"].update(status="failed", error=str(exc))
        raise
    finally:
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    # 完整验收后一起交付安装包与免安装EXE，最终文件放项目dist。
    from .candidate_delivery import deliver_candidate
    deliver_candidate(candidate, product, include_installer=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=("viewer",))
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    result = smoke_installer(args.product, args.candidate)
    print(json.dumps({"product": args.product, "installation_smoke": result["installation_smoke"]["status"]}))
