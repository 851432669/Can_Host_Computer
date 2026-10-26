"""本地授权文件的有界读取，防止超大文件进入解析。"""

from __future__ import annotations

from pathlib import Path

# 输入保护上限与既有 import_authorization 的 1 MiB 语义一致，单位为字节。
MAX_AUTHORIZATION_FILE_BYTES = 1024 * 1024


def read_authorization_limited(path: str | Path) -> str:
    """最多读取上限+1字节后立即判断，超限拒绝且不返回截断数据。

    上层：auth/service.py 的 import_authorization（stat 仅作早期判断，
    读取本身有界以覆盖检查后文件增长的窗口）；下层：文件系统。
    按字节计数而非Unicode字符数，含中文内容同样受限。
    """
    with open(path, "rb") as handle:
        raw = handle.read(MAX_AUTHORIZATION_FILE_BYTES + 1)
    if len(raw) > MAX_AUTHORIZATION_FILE_BYTES:
        raise ValueError("授权文件过大")
    return raw.decode("utf-8")
