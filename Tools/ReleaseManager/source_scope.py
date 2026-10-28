"""源码白名单；拒绝将个人数据、授权文件、私钥及构建缓存加入发布提交。"""
from .config import ROOT, PROJECTS
import os

TOP_FILES = {"VERSION", "CHANGELOG.md", "RELEASING.md", "AGENTS.md"}
SUBDIRS = {"app", "tests", "icons", "drivers", "viewer", "admin_tool"}
SUFFIXES = {".py", ".json", ".pem", ".png", ".ico", ".svg", ".jpg",
            ".spec", ".ps1", ".md", ".txt", ".dll", ".ini", ".xml",
            ".cfg", ".dat", ".h", ".c"}


def allowed(relative):
    """检查单个仓库相对路径，供首次基线及后续发布共同调用。"""
    from pathlib import PurePosixPath
    path = PurePosixPath(relative)
    if relative in TOP_FILES:
        return True
    if any(part.startswith(".") and part != ".gitignore" for part in path.parts):
        return False
    if any(part in {"__pycache__", "build", "dist", "admin-only", "artifacts", "tmp"}
           for part in path.parts):
        return False
    name = path.name.lower()
    if "private" in name or name.endswith((".canlic", ".canauth.json", ".db", ".dpapi")):
        return False
    if path.suffix.lower() not in SUFFIXES and name != ".gitignore":
        return False
    if path.suffix.lower() == ".pem" and "public" not in name:
        return False
    for directory in [entry[0] for entry in PROJECTS.values()] + ["Local/LocalAuthAdmin"]:
        prefix = directory + "/"
        if relative.startswith(prefix):
            rest = path.parts[len(PurePosixPath(directory).parts):]
            return len(rest) == 1 or rest[0] in SUBDIRS
    return relative.startswith("Tools/ReleaseManager/")


def source_files():
    """枚举真实白名单文件；忽略符号链接，避免把范围外内容带入 Git。"""
    result = [name for name in TOP_FILES if (ROOT / name).is_file()]
    directories = [entry[0] for entry in PROJECTS.values()] + ["Tools/ReleaseManager", "Local/LocalAuthAdmin"]
    for directory in directories:
        for folder, children, files in os.walk(ROOT / directory):
            children[:] = [name for name in children if not name.startswith(".")
                           and name not in {"__pycache__", "build", "dist", "admin-only", "artifacts", "tmp"}]
            for name in files:
                path = ROOT / folder / name
                relative = path.relative_to(ROOT).as_posix()
                if not path.is_symlink() and allowed(relative):
                    result.append(relative)
    return sorted(result)
