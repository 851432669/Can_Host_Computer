"""发布入口：prepare 准备版本PR；release 仅从干净主线构建和打标签，不隐式提交。"""
import argparse
from datetime import datetime
import json
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "Tools.ReleaseManager"

from .config import ROOT, PROJECTS, runtime_paths, BEIJING, RELEASE_AUTHOR, available_executable
from .versioning import current_version, bumped, assert_consistent
from .git_release import ensure_new_tag, tag_release
from .builder import build_product, write_manifest
from .test_environment import isolated_test_environment
from .package_smoke import validate_release_products
from .release_gate import require_release_source


def prepare(kind, message):
    """明确选择变更级别后，同步中央及运行时版本，追加中文发布履历。"""
    version = bumped(assert_consistent(), kind)
    ensure_new_tag(version)
    for directory, name, _ in PROJECTS.values():
        available_executable(ROOT / directory, name, version)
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
    """三个产品、集成签发页及发布工具各用独立进程回归，避免 app 包名串用。"""
    for directory in [item[0] for item in PROJECTS.values()] + ["Local/LocalAuthAdmin", "Tools/ReleaseManager"]:
        with isolated_test_environment() as environment:
            subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                           cwd=ROOT / directory, env=environment, check=True)


def finalize_release(executables, version, sha):
    """实际三款自检、源码及清单都成功，才允许创建正式标签。"""
    require_release_source(sha)
    checks = validate_release_products(executables, version)
    require_release_source(sha)
    write_manifest(executables, version, sha, False, checks)
    # 所有清单写入都先完成；Git标签是最后的发布动作，避免写盘失败留下正式标签。
    manifest = write_manifest(executables, version, sha, True, checks)
    require_release_source(sha)
    tag_release(version, sha)
    return manifest


def main():
    """不提供设备烧写；release 不自动提交或推送，失败门禁阻止正式标签。"""
    parser = argparse.ArgumentParser(description="统一桌面软件版本及 Git 发布管理")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    prep = sub.add_parser("prepare")
    prep.add_argument("kind", choices=("patch", "minor", "major"))
    prep.add_argument("--message", required=True)
    build = sub.add_parser("build")
    build.add_argument("product", choices=tuple(PROJECTS))
    native = sub.add_parser("native", help="只编译原生模块试点，不发布 EXE 或变更版本")
    native.add_argument("product", choices=("local", "cloud"))
    native_test = sub.add_parser("test-native", help="独立进程加载原生模块运行客户端全量回归")
    native_test.add_argument("product", choices=("local", "cloud"))
    release = sub.add_parser("release")
    release.add_argument("--message", required=True)
    sub.add_parser("test")
    verify = sub.add_parser("verify", help="只读验证发行文件，签名模式不依赖网络")
    verify.add_argument("--manifest", required=True)
    trust = verify.add_mutually_exclusive_group(required=True)
    trust.add_argument("--hash-only", action="store_true", help="只检查可信清单哈希，不证明发布者身份")
    trust.add_argument("--public-key", help="管理员可信配发的独立发布公钥")
    verify.add_argument("--signature")
    sign = sub.add_parser("sign-manifest", help="管理员用独立密码保护私钥签署发布清单")
    sign.add_argument("--manifest", required=True)
    sign.add_argument("--private-key", required=True)
    args = parser.parse_args()
    if args.action == "status":
        print(f"统一桌面软件版本：{assert_consistent()}；标签 v{current_version()}")
    elif args.action == "prepare":
        prepare(args.kind, args.message)
    elif args.action == "test":
        test_all()
    elif args.action == "build":
        print(build_product(args.product))
    elif args.action == "native":
        from .native_build import compile_product
        print(compile_product(args.product))
    elif args.action == "test-native":
        with isolated_test_environment() as environment:
            subprocess.run([sys.executable, "-m", "Tools.ReleaseManager.native_test", args.product],
                           cwd=ROOT, env=environment, check=True)
    elif args.action == "verify":
        from .integrity import verify_manifest
        if args.hash_only and args.signature:
            parser.error("仅哈希模式不能指定签名")
        print(json.dumps(verify_manifest(args.manifest, signature=args.signature,
                                        public_key=args.public_key), ensure_ascii=False, indent=2))
    elif args.action == "sign-manifest":
        from getpass import getpass
        from .manifest_signature import sign_manifest
        password = getpass("独立发布私钥密码（不保存）：").encode("utf-8")
        print(sign_manifest(args.manifest, args.private_key, password=password))
    else:
        version = assert_consistent()
        ensure_new_tag(version)
        for directory, name, _ in PROJECTS.values():
            available_executable(ROOT / directory, name, version)
        sha = require_release_source()
        test_all()
        require_release_source(sha)
        executables = [build_product(product) for product in PROJECTS]
        # 源码发生并发修改或构建失败时，不创建正式标签。
        print(json.dumps(finalize_release(executables, version, sha), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
