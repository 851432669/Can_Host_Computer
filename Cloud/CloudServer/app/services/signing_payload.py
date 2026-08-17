"""生成确定性的授权签名载荷，服务端与签发工具必须对同一字节签名。"""

from __future__ import annotations

import hashlib
import json


def canonical_payload(data: dict) -> bytes:
    """字段排序、无多余空格并保留 UTF-8，确保跨电脑结果一致。"""
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def payload_sha256(data: dict) -> str:
    """构建或格式化payload sha256相关数据或处理结果。"""
    return hashlib.sha256(canonical_payload(data)).hexdigest()
