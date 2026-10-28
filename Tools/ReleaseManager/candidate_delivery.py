"""将校验后的测试包交付到对应项目dist，安装包必须配套同次免安装EXE。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from .config import ROOT, PROJECTS


def digest(path):
    """分块核对交付副本，避免把复制成功当成文件完整性验证。"""
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def deliver_candidate(candidate, product, include_installer=False):
    """只复制清单绑定的EXE，不复制数据库、私钥或构建缓存；冲突文件保留。"""
    if product not in PROJECTS or (include_installer and product != "viewer"):
        raise ValueError("安装包仅适用于管理员工具")
    candidate = Path(candidate).resolve()
    if not candidate.is_relative_to((ROOT / "build").resolve()):
        raise ValueError("候选目录必须位于根build内")
    metadata = json.loads((candidate / "candidate-source.json").read_text(encoding="utf-8"))
    version = metadata["version"]
    if metadata.get("official_release") is not False or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("交付入口只接受带软件版本号的测试候选")
    # 单次候选目录名在build内唯一；不用正式发行名，避免测试包占用正式版本位置。
    round_id = candidate.name.removeprefix("task31-candidates-")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", round_id):
        raise ValueError("测试轮次标识无效")
    directory, title, _ = PROJECTS[product]
    report = json.loads((candidate / product / "candidate-checks.json").read_text(encoding="utf-8"))
    source = candidate / product / f"{title}_v{version}.exe"
    if report.get("status") != "passed" or Path(report["path"]).resolve() != source:
        raise ValueError("缺少匹配的EXE成功校验")
    sources = [(source, report["sha256"])]
    if include_installer:
        installer = json.loads((candidate / "installers/viewer-installer-checks.json").read_text(encoding="utf-8"))
        setup = candidate / "installers" / f"{title}_TestSetup_v{version}.exe"
        if (installer.get("installation_smoke", {}).get("status") != "passed"
                or Path(installer["path"]).resolve() != setup
                or installer["source_exe_sha256"] != report["sha256"]):
            raise ValueError("安装包未验收或与免安装EXE不属于同次构建")
        sources.append((setup, installer["sha256"]))
    output = ROOT / directory / "dist"
    pending = []
    # 先检查整组，避免因已有同名旧包而覆盖用户产物。
    for path, expected in sources:
        target = output / f"{path.stem}_test{round_id}.exe"
        if path.is_symlink() or digest(path) != expected:
            raise ValueError("候选源文件哈希不匹配")
        if target.exists() and (target.is_symlink() or digest(target) != expected):
            raise FileExistsError(f"禁止覆盖已有交付文件：{target}")
        pending.append((path, target, expected))
    output.mkdir(parents=True, exist_ok=True)
    files = []
    for source, target, expected in pending:
        if not target.exists():
            created = False
            try:
                with target.open("xb") as destination:
                    created = True
                    with source.open("rb") as stream:
                        shutil.copyfileobj(stream, destination)
            except FileExistsError:
                raise
            except Exception:
                if created:
                    target.unlink(missing_ok=True)
                raise
        if digest(target) != expected:
            raise ValueError("交付副本哈希不匹配")
        files.append({"path": str(target), "sha256": expected})
    result = {"product": product, "version": version, "test_candidate": True, "files": files}
    (candidate / f"{product}-dist-delivery.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("product", choices=tuple(PROJECTS))
    parser.add_argument("--include-installer", action="store_true")
    args = parser.parse_args()
    print(json.dumps(deliver_candidate(args.candidate, args.product, args.include_installer), ensure_ascii=False))
