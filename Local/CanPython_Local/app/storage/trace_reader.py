"""任务详情读取接口：校验归属和每块摘要；导出/补传按块读取，不依赖GUI。"""
import hashlib
import json
from pathlib import Path
from .trace_codec import frames, unseal

def task_detail(store, task_id):
    """登录后的仓库调用；账号目录隔离之外，再核对owner_id防止错误连接。"""
    store.connection.row_factory = None
    cursor = store.connection.execute("SELECT * FROM trace_tasks WHERE task_id=?", (task_id,))
    row = cursor.fetchone()
    if row is None:
        raise ValueError("该记录没有详细轨迹（旧记录不会补造报文）")
    task = dict(zip([column[0] for column in cursor.description], row))
    if store.scope is None or task["owner_id"] != store.scope.owner_id:
        raise PermissionError("不能读取其他账号的轨迹")
    if task["details_purged"]:
        raise ValueError("详细轨迹已按保留策略清理，烧录摘要仍保留")
    task["context"] = json.loads(task.pop("context_json"))
    snapshot_cursor = store.connection.execute(
        "SELECT * FROM upgrade_device_snapshots WHERE upgrade_id=?", (task_id,))
    snapshot = snapshot_cursor.fetchone()
    if snapshot is not None:
        # 从本次不可变快照取设备名/UID/版本，绝不使用当前连接缓存给历史记录补值。
        task["context"]["device_snapshot"] = dict(zip(
            [column[0] for column in snapshot_cursor.description], snapshot))
    task["steps"] = [dict(zip(("sequence","elapsed_us","name","detail"), item)) for item in
                     store.connection.execute("""SELECT sequence,elapsed_us,name,detail
                         FROM trace_steps WHERE task_id=? ORDER BY sequence""", (task_id,))]
    task["chunks"] = [dict(zip(("sequence","frame_count","sha256","stored_bytes","stored_offset","raw_sha256"), item)) for item in
                      store.connection.execute("""SELECT sequence,frame_count,sha256,stored_bytes,stored_offset,raw_sha256 FROM trace_chunks
                          WHERE task_id=? ORDER BY sequence""", (task_id,))]
    task["complete"] = bool(task["complete"] and
                             [x["sequence"] for x in task["chunks"]] == list(range(len(task["chunks"]))))
    return task

def read_chunk(store, task, chunk):
    """先验证文件摘要，再认证解密；缺块不能作为完整导出/补传。"""
    path = Path(store.path).parent / "traces" / task["task_id"] / "frames.enc"
    if not 28 <= chunk["stored_bytes"] <= 66000 or chunk["stored_offset"] < 0:
        raise ValueError("轨迹块尺寸异常")
    with path.open("rb") as stream:
        stream.seek(chunk["stored_offset"])
        blob = stream.read(chunk["stored_bytes"])
    if hashlib.sha256(blob).hexdigest() != chunk["sha256"]:
        raise ValueError("轨迹块损坏")
    raw = unseal(store.scope.key, blob,
                 f'{store.scope.owner_id}:{task["task_id"]}:{chunk["sequence"]}')
    if hashlib.sha256(raw).hexdigest() != chunk["raw_sha256"]:
        raise ValueError("轨迹原始块校验失败")
    return raw

def iter_frames(store, task):
    """供ASC导出使用；每次内存只持有一个块。"""
    for chunk in task["chunks"]:
        yield from frames(read_chunk(store, task, chunk))

def page_frames(store, task_id, page=1, size=200):
    """本地查看器调用；跳过前面完整块，不为翻页解密整个任务。"""
    task = task_detail(store, task_id)
    size = max(1,min(int(size),500))
    total = task["frame_count"]
    pages = max(1,(total+size-1)//size)
    page = max(1,min(int(page),pages))
    skip, rows = (page-1)*size, []
    for chunk in task["chunks"]:
        if skip >= chunk["frame_count"]:
            skip -= chunk["frame_count"]
            continue
        for item in frames(read_chunk(store,task,chunk)):
            if skip:
                skip -= 1
            else:
                rows.append(item)
                if len(rows) == size:
                    break
        if len(rows) == size:
            break
    return {"rows":rows,"page":page,"pages":pages,"total":total,"complete":task["complete"]}
