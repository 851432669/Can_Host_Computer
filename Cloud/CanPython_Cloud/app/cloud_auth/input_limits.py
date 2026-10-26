"""离线许可证文件的有界读取，防止超大文件进入解析。"""

from __future__ import annotations

from pathlib import Path

from .crypto import MAX_LICENSE_BLOB_BYTES


def read_license_limited(path: Path) -> bytes:
    """最多读取上限+1字节后立即判断，超限拒绝且不返回截断数据。

    上层：license_store.read_license、license_service 与 cloud_auth/service.py
    的各文件读取入口；下层：文件系统。不使用stat作为唯一防线，
    即使文件在检查后增长，读取本身也有界。
    """
    with open(path, "rb") as handle:
        blob = handle.read(MAX_LICENSE_BLOB_BYTES + 1)
    if len(blob) > MAX_LICENSE_BLOB_BYTES:
        raise ValueError("许可证文件超过 1 MiB 大小上限")
    return blob
