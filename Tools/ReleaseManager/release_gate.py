"""正式发布源码门禁：用户确认版本 PR、晋升 PR 后，才能在干净 master 构建。"""
from .git_release import git, changed_sources, commit_id


def require_release_source(expected_sha=None):
    """CLI 开始及打标签前复核；不切分支、不自动提交、不吞入其他暂存项。"""
    branch = git("branch", "--show-current").decode("utf-8").strip()
    if branch != "master":
        raise ValueError("正式发布仅允许在已晋升的 master 执行，请先完成 PR 流程")
    if git("status", "--porcelain", "--untracked-files=no").strip() or changed_sources():
        raise ValueError("正式发布要求干净主线且发布白名单无改动，请先通过 PR 集成")
    sha = commit_id()
    if expected_sha is not None and sha != expected_sha:
        raise ValueError("发布过程中源码提交发生变化，禁止继续发布")
    return sha
