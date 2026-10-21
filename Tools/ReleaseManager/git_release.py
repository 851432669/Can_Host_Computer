"""Git 发布边界：仅提交白名单文件，并保留用户原有的其他暂存内容。"""
import subprocess
import tempfile
import os
from pathlib import Path
from .config import ROOT, RELEASE_AUTHOR
from .source_scope import source_files, allowed


def git(*args, input=None):
    """不经 shell 执行 Git；失败即停止，不重置、不推送。"""
    # 仅对当前发布命令禁用自动历史压缩；不修改仓库配置或干预已运行的维护任务。
    environment = dict(os.environ, GIT_AUTHOR_NAME=RELEASE_AUTHOR,
                       GIT_COMMITTER_NAME=RELEASE_AUTHOR)
    return subprocess.check_output(
        ["git", "-c", "maintenance.auto=false", "-c", "gc.auto=0", *args],
        cwd=ROOT, input=input, env=environment)


def commit_id():
    """发布清单和标签共同引用的完整提交号。"""
    return git("rev-parse", "HEAD").decode().strip()


def changed_sources():
    """只检查发布范围的差异；其他固件、文档的脏状态不被误提交。"""
    tracked = git("ls-files", "-z").decode("utf-8").split("\0")
    paths = sorted(set(source_files()) | {p for p in tracked if allowed(p)})
    # Git --pathspec-from-file 避免 Windows 命令行长度限制。
    with tempfile.TemporaryDirectory(prefix="can-release-") as folder:
        file = Path(folder) / "sources.txt"
        file.write_bytes(b"\0".join(p.encode("utf-8") for p in paths) + b"\0")
        tracked_set = set(tracked)
        untracked = [p for p in paths if p not in tracked_set]
        changed = git("diff", "HEAD", "--name-only", "-z", "--", *[
            "Local/CanPython_Local", "Cloud/CanPython_Cloud", "Tools/CanAuditViewer",
            "Tools/ReleaseManager", "VERSION", "CHANGELOG.md", "RELEASING.md", "AGENTS.md"
        ]).decode("utf-8").split("\0")
        return sorted(set(untracked + [p for p in changed if p and allowed(p)]))


def commit_sources(version, message):
    """提交当前发布源码（包括新源码和删除）；不吞入已暂存的 Word 文档。"""
    changes = changed_sources()
    if not changes:
        return commit_id()
    with tempfile.TemporaryDirectory(prefix="can-release-") as folder:
        path = Path(folder) / "paths.txt"
        path.write_bytes(b"\0".join(p.encode("utf-8") for p in changes) + b"\0")
        args = [f"--pathspec-from-file={path}", "--pathspec-file-nul"]
        git("add", "-f", "-A", *args)
        git("commit", "--only", "-m", f"release: v{version} {message}", *args)
    return commit_id()


def ensure_new_tag(version):
    """发布版本不可覆盖；重复版本需先按规则升级。"""
    if git("tag", "--list", f"v{version}").strip():
        raise ValueError(f"v{version} 已存在，禁止覆盖发布标签")


def tag_release(version, sha):
    """构建验证全部成功后，才给对应源码提交添加附注标签。"""
    ensure_new_tag(version)
    if changed_sources() or commit_id() != sha:
        raise ValueError("构建过程中发布源码发生变化，拒绝打标签；请重新发布")
    git("tag", "-a", f"v{version}", sha, "-m", f"Desktop release {version}")
