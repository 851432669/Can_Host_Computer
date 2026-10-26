"""发行输入有界读取：供清单/签名层复用，不信任读取前的文件大小快照。"""
from pathlib import Path


def read_limited(path, limit, message):
    """上层完整性/验签入口调用；读取至多 limit+1 字节，超限拒绝且不返回截断内容。"""
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(message)
    return raw
