"""生成并验证数据库迁移包清单。

清单只保存摘要、表计数和迁移版本，不保存密码或私钥内容。服务器导入前
必须先通过本模块校验，避免传输损坏或误用其他迁移包。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePath


REQUIRED_FILES = (
    "database.sql",
    "table_counts.tsv",
    "alembic_version.txt",
    "license_private_key.pem",
)
BEIJING_TIMEZONE = timezone(timedelta(hours=8), name="Asia/Shanghai")


def _safe_file(bundle_dir: Path, name: str) -> Path:
    """仅允许访问迁移包根目录中的普通文件，阻止目录穿越。"""
    pure = PurePath(name)
    if pure.is_absolute() or len(pure.parts) != 1 or name in (".", ".."):
        raise ValueError(f"迁移清单包含不安全路径：{name}")
    path = bundle_dir / name
    if not path.is_file():
        raise ValueError(f"迁移包缺少文件：{name}")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_table_counts(path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw_line.strip():
            continue
        parts = raw_line.split("\t")
        if len(parts) != 2 or not parts[0].strip():
            raise ValueError(f"表计数文件第 {line_number} 行格式错误")
        try:
            count = int(parts[1])
        except ValueError as exc:
            raise ValueError(f"表计数文件第 {line_number} 行不是整数") from exc
        if count < 0:
            raise ValueError(f"表计数文件第 {line_number} 行不能为负数")
        counts[parts[0].strip()] = count
    return dict(sorted(counts.items()))


def build_manifest(bundle_dir: Path) -> dict[str, object]:
    """根据已导出的文件生成确定性的迁移清单。"""
    bundle_dir = bundle_dir.resolve()
    files: dict[str, dict[str, object]] = {}
    for name in REQUIRED_FILES:
        path = _safe_file(bundle_dir, name)
        files[name] = {"sha256": _sha256(path), "size_bytes": path.stat().st_size}

    alembic_version = (bundle_dir / "alembic_version.txt").read_text(
        encoding="utf-8"
    ).strip()
    if not alembic_version:
        raise ValueError("Alembic 版本为空")

    return {
        "format_version": 1,
        "created_at_beijing": datetime.now(BEIJING_TIMEZONE).isoformat(
            timespec="seconds"
        ),
        "alembic_version": alembic_version,
        "table_counts": _load_table_counts(bundle_dir / "table_counts.tsv"),
        "files": files,
    }


def verify_manifest(bundle_dir: Path) -> dict[str, object]:
    """验证清单格式、必需文件、文件大小和 SHA-256 摘要。"""
    bundle_dir = bundle_dir.resolve()
    manifest_path = _safe_file(bundle_dir, "manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format_version") != 1:
        raise ValueError("不支持的迁移清单版本")

    files = manifest.get("files")
    if not isinstance(files, dict):
        raise ValueError("迁移清单文件集合不完整")
    # 先检查所有键的路径安全，再检查集合，确保恶意路径得到明确拒绝。
    for name in files:
        _safe_file(bundle_dir, name)
    if set(files) != set(REQUIRED_FILES):
        raise ValueError("迁移清单文件集合不完整")
    for name, metadata in files.items():
        path = _safe_file(bundle_dir, name)
        if not isinstance(metadata, dict):
            raise ValueError(f"文件元数据格式错误：{name}")
        if path.stat().st_size != metadata.get("size_bytes"):
            raise ValueError(f"文件大小不一致：{name}")
        if _sha256(path) != metadata.get("sha256"):
            raise ValueError(f"文件摘要不一致：{name}")
    return manifest


def compare_table_counts(expected: dict[str, int], actual: dict[str, int]) -> None:
    """严格比较导出前和导入后的逐表行数。"""
    differences: list[str] = []
    for table in sorted(set(expected) | set(actual)):
        before = expected.get(table)
        after = actual.get(table)
        if before != after:
            differences.append(f"{table}: 导出={before}, 导入={after}")
    if differences:
        raise ValueError("数据库表计数不一致：" + "; ".join(differences))


def _main() -> int:
    parser = argparse.ArgumentParser(description="生成或验证 CAN Cloud 数据迁移清单")
    parser.add_argument("action", choices=("create", "verify", "compare-counts"))
    parser.add_argument("bundle_dir", type=Path)
    parser.add_argument("--actual-counts", type=Path)
    args = parser.parse_args()

    if args.action == "create":
        manifest = build_manifest(args.bundle_dir)
        output = args.bundle_dir / "manifest.json"
        output.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"迁移清单已生成：{output}")
    elif args.action == "verify":
        verify_manifest(args.bundle_dir)
        print("迁移包校验通过")
    else:
        if args.actual_counts is None:
            parser.error("compare-counts 必须提供 --actual-counts")
        manifest = verify_manifest(args.bundle_dir)
        compare_table_counts(
            manifest["table_counts"], _load_table_counts(args.actual_counts)
        )
        print("导入后的逐表行数与本地备份完全一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
