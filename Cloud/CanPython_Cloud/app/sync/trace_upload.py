"""详细轨迹补传：队列只存任务引用，认证后按块解密上传，不重复落盘明文。"""
import base64
import hashlib
import zlib
from types import SimpleNamespace
from ..storage.secure_db import connect_database
from ..storage.trace_reader import task_detail, read_chunk

def upload_trace(scope, api, token, payload):
    """同步线程调用；服务器每个任务/块幂等，网络中断后可重复执行整次上传。"""
    db = connect_database(scope.directory / "audit.db", scope.key, readonly=True)
    try:
        store = SimpleNamespace(path=scope.directory / "audit.db", scope=scope, connection=db)
        task = task_detail(store, payload["task_id"])
        manifest = {k:v for k,v in task.items() if k not in ("owner_id","chunks")}
        manifest["operator_public_id"] = scope.account_id
        manifest["chunks"] = [{"sequence": c["sequence"], "frame_count": c["frame_count"],
                               "sha256": c["raw_sha256"]}
                              for c in task["chunks"]]
        ack = api._request("/trace-tasks/manifest", manifest, token)
        received = set((ack or {}).get("received_sequences", []))
        for chunk in task["chunks"]:
            if chunk["sequence"] in received:
                continue
            raw = read_chunk(store, task, chunk)
            api._request(f"/trace-tasks/{task['task_id']}/chunks/{chunk['sequence']}",
                {"compressed_base64": base64.b64encode(zlib.compress(raw, 3)).decode(),
                 "sha256": hashlib.sha256(raw).hexdigest()}, token)
        api._request(f"/trace-tasks/{task['task_id']}/complete", {}, token)
        writable = connect_database(scope.directory / "audit.db", scope.key)
        try:
            writable.execute("UPDATE trace_tasks SET synced=1 WHERE task_id=?", (task["task_id"],))
            writable.commit()
        finally:
            writable.close()
    finally:
        db.close()
