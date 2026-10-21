"""发布入口：prepare 变更版本，release 同步 Git 与 EXE；没有自动推送。"""
import argparse
from datetime import datetime
import json
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "Tools.ReleaseManager"

from .config import ROOT, PROJECTS, runtime_paths, BEIJING, RELEASE_AUTHOR
from .versioning import current_version, bumped, assert_consistent
from .git_release import commit_sources, ensure_new_tag, tag_release
from .builder import build_product, write_manifest


def prepare(kind, message):
    """明确选择变更级别后，同步中央及运行时版本，追加中文发布履历。"""
    version = bumped(assert_consistent(), kind)
    ensure_new_tag(version)
    for directory, _, _ in PROJECTS.values():
        if (ROOT / directory / f"dist/v{version}").exists():
            raise ValueError("目标版本已有输出目录，请检查，不自动覆盖")
    (ROOT / "VERSION").write_text(version + "\n", encoding="utf-8")
    for path in runtime_paths():
        path.write_text(json.dumps({"version": version, "author": RELEASE_AUTHOR}) + "\n", encoding="utf-8")
    log = ROOT / "CHANGELOG.md"
    previous = log.read_text(encoding="utf-8")
    header, content = previous.split("\n", 1)
    entry = f"\n## {version} — {datetime.now(BEIJING):%Y-%m-%d}\n\n- {message}\n"
    log.write_text(header + "\n" + entry + content, encoding="utf-8")
    print(f"版本已准备：{version}；尚未提交、打标签或构建")


def test_all():
    """三个项目及发布工具各用独立进程回归，避免 app 包名串用。"""
    for directory in [item[0] for item in PROJECTS.values()] + ["Tools/ReleaseManager"]:
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=ROOT / directory, check=True)


def finalize_release(executables, version, sha):
    """先确保清单可以生成，再创建正式标签，防止清单阶段失败却留下发布标签。"""
    write_manifest(executables, version, sha, False)
    tag_release(version, sha)
    return write_manifest(executables, version, sha, True)


def main():
    """命令解析不提供设备烧写功能；release 只在本地提交，不触及远端。"""
    parser = argparse.ArgumentParser(description="统一桌面软件版本及 Git 发布管理")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    prep = sub.add_parser("prepare")
    prep.add_argument("kind", choices=("patch", "minor", "major"))
    prep.add_argument("--message", required=True)
    build = sub.add_parser("build")
    build.add_argument("product", choices=tuple(PROJECTS))
    release = sub.add_parser("release")
    release.add_argument("--message", required=True)
    sub.add_parser("test")
    args = parser.parse_args()
    if args.action == "status":
        print(f"统一桌面软件版本：{assert_consistent()}；标签 v{current_version()}")
    elif args.action == "prepare":
        prepare(args.kind, args.message)
    elif args.action == "test":
        test_all()
    elif args.action == "build":
        print(build_product(args.product))
    else:
        version = assert_consistent()
        ensure_new_tag(version)
        for directory, name, _ in PROJECTS.values():
            if (ROOT / directory / f"dist/v{version}/{name}_v{version}.exe").exists():
                raise FileExistsError("发行文件已存在，禁止覆盖；请检查后选择新版本")
        test_all()
        sha = commit_sources(version, args.message)
        executables = [build_product(product) for product in PROJECTS]
        # 源码发生并发修改或构建失败时，不创建正式标签。
        print(json.dumps(finalize_release(executables, version, sha), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
