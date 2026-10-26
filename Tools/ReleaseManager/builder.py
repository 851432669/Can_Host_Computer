"""构建和校验层：隔离 DLL 搜索环境，生成可追溯 SHA256 清单。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import importlib.metadata
from datetime import datetime
from .config import ROOT, PROJECTS, BEIJING, RELEASE_AUTHOR, available_executable
from .versioning import assert_consistent
from .git_release import commit_id
from .integrity import file_hash
from .native_build import compile_product
from .native_archive import verify_native_archive
from .test_environment import isolated_test_environment
from .package_smoke import smoke_product


def build_product(product):
    """只打包选定 EXE；正式统一发布由 CLI 调度测试、提交、构建和标签。"""
    version = assert_consistent()
    directory, name, spec = PROJECTS[product]
    project = ROOT / directory
    exe = available_executable(project, name, version)
    output = exe.parent
    native_manifest = compile_product(product)
    env = os.environ.copy()
    if native_manifest:
        env["CAN_NATIVE_MANIFEST"] = str(native_manifest)
        # 原生加载成功不等于行为一致；同一套全量回归通过后才允许打入发行 EXE。
        with isolated_test_environment() as test_environment:
            subprocess.run([sys.executable, "-m", "Tools.ReleaseManager.native_test", product],
                           cwd=ROOT, env=test_environment, check=True)
    # 先解析 Git 绝对路径，再隔离 PATH；spec 读取提交号时仍能找到 Git。
    git_executable = shutil.which("git")
    if not git_executable:
        raise FileNotFoundError("发布构建需要先安装 Git 并将其加入 PATH")
    env["CAN_RELEASE_GIT"] = git_executable
    # 保留 Python 与系统 DLL，避免其他软件 PATH 的 Qt/ICU 同名库污染。
    system = Path(env.get("SystemRoot", "C:/Windows"))
    env["PATH"] = os.pathsep.join(map(str, [Path(sys.executable).parent,
        Path(sys.prefix), Path(sys.base_prefix), system / "System32", system,
        system / "System32/Wbem"]))
    env["PYTHONUTF8"] = "1"
    env["PYINSTALLER_CONFIG_DIR"] = str(project / "build/release_cache")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--workpath", "build/release", "--distpath", str(output), spec],
        cwd=project, env=env, check=True)
    verify_exe(exe, version)
    smoke_product(product, exe, version)
    # 查看器私钥仅以独立 DPAPI 文件保留在管理员发行目录，绝不嵌入 EXE。
    private = project / "admin-only/audit_admin_private.dpapi"
    if product == "viewer" and private.exists():
        target = output / "admin-only" / private.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != private.read_bytes():
            raise ValueError("发行目录已有不同管理员密钥，禁止覆盖")
        if not target.exists():
            shutil.copy2(private, target)
    return exe


def verify_exe(path, version):
    """检查实际 PE 版本及内置运行版本，阻止仅重命名文件伪装发布。"""
    import pefile
    from PyInstaller.archive.readers import CArchiveReader
    pe = pefile.PE(str(path))
    fields = {key.decode(): value.decode() for group in pe.FileInfo
              for item in group if hasattr(item, "StringTable")
              for table in item.StringTable for key, value in table.entries.items()}
    pe.close()
    if (fields.get("ProductVersion") != version or fields.get("FileVersion") != version
            or fields.get("Comments") != f"Git {commit_id()}"
            or fields.get("Author") != RELEASE_AUTHOR
            or fields.get("CompanyName") != RELEASE_AUTHOR):
        raise ValueError(f"EXE 文件属性版本不一致：{path}")
    archive = CArchiveReader(str(path))
    # Windows TOC 使用反斜杠；逻辑资源名先归一化再查找，避免打包成功但校验误报。
    resource = next(name for name in archive.toc
                    if name.replace("\\", "/") == "app/software_release.json")
    embedded = json.loads(archive.extract(resource))
    if embedded["version"] != version:
        raise ValueError("EXE 内置运行版本不一致")
    forbidden = ("private.dpapi", ".db", ".canlic", ".canauth.json")
    if any(name.lower().endswith(forbidden) for name in archive.toc):
        raise ValueError("EXE 内含不应分发的密钥或用户数据")
    product = next(key for key, (_, name, _) in PROJECTS.items()
                   if Path(path).name == f"{name}_v{version}.exe")
    verify_native_archive(archive, product)


def write_manifest(executables, version, sha, tagged, self_checks=None):
    """仅记录非敏感发布信息，私钥不计入公共文件清单。"""
    manifest = {
        "author": RELEASE_AUTHOR,
        "version": version, "git_commit": sha, "git_tag": f"v{version}" if tagged else None,
        "built_at_beijing": datetime.now(BEIJING).isoformat(timespec="seconds"),
        "scope": "Local / Cloud / CanAuditViewer 桌面源码；不含服务器和 STM32 固件源码变更",
        "python": sys.version,
        "build_dependencies": {name: importlib.metadata.version(name) for name in
            ("pyinstaller", "PyQt6", "cryptography", "python-can", "sqlcipher3-wheels")},
        "files": [{"path": p.relative_to(ROOT).as_posix(), "size": p.stat().st_size,
                   "sha256": file_hash(p)}
                  for p in executables],
    }
    # Virtual CAN 的演示 HEX 来自外部固件构建，单独记录来源哈希。
    manifest["simulation_inputs"] = [
        {"path": p.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        for p in (ROOT / "Can_App/MDK-ARM/CAN").glob("Primary*/*.hex")]
    if self_checks is not None:
        manifest["self_checks"] = self_checks
    # 发布目录仅放 EXE；清单按版本留存在构建目录，避免覆盖旧版本的校验记录。
    destination = ROOT / "build" / f"release-manifest_v{version}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
