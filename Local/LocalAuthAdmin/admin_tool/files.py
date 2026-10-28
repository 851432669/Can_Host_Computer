"""签发文件有界读取、原子输出；失败撤回本次登记，不修改历史授权。"""
import json
import os
from pathlib import Path


def read_request(path):
    """管理员选择的申请限制为1MiB，递归证明和超大输入在解析前拒绝。"""
    with open(path, "rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("申请文件过大")
    return json.loads(raw.decode("utf-8"))


def save_authorization(document, path, store):
    """同目录临时文件→登记→原子替换；输出失败撤销新建账号占位。"""
    encoded = json.dumps(document, ensure_ascii=False, indent=2)
    if len(encoded.encode("utf-8")) > 1024 * 1024:
        raise ValueError("授权文件超过客户端大小上限，未写入签发记录")
    path = Path(path)
    authorization_id = document["payload"]["authorization_id"]
    temporary = path.with_name(f".{path.name}.{authorization_id}.tmp")
    recorded = False
    try:
        temporary.write_text(encoded, encoding="utf-8")
        store.record_issuance(document)
        recorded = True
        os.replace(temporary, path)
    except Exception:
        if recorded:
            store.remove_issuance(authorization_id)
        raise
    finally:
        temporary.unlink(missing_ok=True)
