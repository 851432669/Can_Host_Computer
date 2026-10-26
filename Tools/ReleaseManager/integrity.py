"""发行完整性校验：可信清单的 SHA256，或独立发布公钥验证的离线签名清单。"""
import hashlib
import json
from pathlib import Path
import re
from .config import ROOT, PROJECTS, RELEASE_AUTHOR
from .versioning import parse_version
from .input_limits import read_limited

MAX_MANIFEST_BYTES = 4 * 1024 * 1024


def file_hash(path):
    """构建/校验共用的流式哈希，不将整个 EXE 一次载入内存。"""
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest_bytes(path):
    """签名和解析共用同一份原始字节；拒绝过大清单。"""
    return read_limited(path, MAX_MANIFEST_BYTES, "发布清单过大")


def validate_manifest(raw):
    """签名前/验证后调用；只允许三款带版本 EXE 的精确白名单，不接受路径穿越。"""
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("发布清单过大")
    try:
        document = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise ValueError("发布清单格式无效") from exc
    if not isinstance(document, dict) or not isinstance(document.get("version"), str):
        raise ValueError("发布清单格式或版本无效")
    version = document["version"]
    parse_version(version)
    if document.get("author") != RELEASE_AUTHOR or document.get("git_tag") != "v" + version:
        raise ValueError("清单署名或正式发布标签不一致")
    commit = document.get("git_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("清单源码提交号无效")
    expected = {f"{directory}/dist/{name}_v{version}.exe" for directory, name, _ in PROJECTS.values()}
    entries = document.get("files")
    if not isinstance(entries, list) or len(entries) != len(expected):
        raise ValueError("清单必须包含三款桌面软件")
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("清单文件条目无效")
        name, size, digest = entry.get("path"), entry.get("size"), entry.get("sha256")
        if not isinstance(name, str) or name not in expected:
            raise ValueError("清单包含重复文件或范围外路径")
        expected.remove(name)
        if (type(size) is not int or size <= 0 or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("清单大小或 SHA256 无效")
    return document


def verify_manifest(path, *, root=ROOT, signature=None, public_key=None):
    """CLI 调用；只读检查，不执行 EXE，不联网；签名模式的公钥必须由管理员可信配发。"""
    raw = manifest_bytes(path)
    if (signature is None) != (public_key is None):
        raise ValueError("签名文件与可信发布公钥必须同时指定")
    if signature is not None:
        from .manifest_signature import verify_signature
        verify_signature(raw, Path(signature), Path(public_key))
    document = validate_manifest(raw)
    base = Path(root).resolve()
    for entry in document["files"]:
        file = base / entry["path"]
        if not file.resolve().is_relative_to(base) or file.is_symlink():
            raise ValueError("发行文件不能链接到范围外路径")
        if file.stat().st_size != entry["size"] or file_hash(file) != entry["sha256"]:
            raise ValueError("发行文件已损坏或被修改：" + entry["path"])
    return {"version": document["version"], "git_commit": document["git_commit"],
            "verified_files": len(document["files"]),
            "verification": "Ed25519 + SHA256" if signature else "SHA256（仅完整性，不证明发布者身份）"}
