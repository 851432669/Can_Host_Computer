"""单任务异步采集器：CAN线程不做压缩/磁盘IO，后台分块加密并提交清单。"""
import hashlib
import json
import os
from pathlib import Path
import queue
import threading
import time
from .secure_db import connect_database
from .trace_codec import pack_frame, seal
from .trace_schema import ensure_trace_schema
from .trace_policy import check_budget, limit_bytes

class TraceRecorder:
    """工作线程创建并结束；transport只调用frame/step，密钥绝不写入轨迹。"""
    def __init__(self, request, task_id, operation, context=None):
        """启动前同步持久化任务，失败则不允许执行破坏性操作。"""
        self.request, self.task_id = request, task_id
        self.root = Path(request.database_path).parent / "traces" / task_id
        self.queue = queue.Queue(maxsize=8192)
        self.error = ""
        self.count = 0
        self.begin = time.monotonic_ns()
        self.started_at = time.time()
        self.stop = threading.Event()
        self.result, self.reason = "INTERRUPTED", ""
        self.last_step = "开始"
        db = connect_database(request.database_path, request.database_key)
        try:
            ensure_trace_schema(db)
            self.used_bytes = check_budget(db)
            self.root.mkdir(parents=True, exist_ok=True)
            db.execute("""INSERT INTO trace_tasks(task_id,operation,owner_id,username,
                started_at,context_json) VALUES(?,?,?,?,?,?)""",
                (task_id, operation, request.owner_id, request.operator_username,
                 self.started_at, json.dumps(dict(context or {}, computer_id=request.computer_id), ensure_ascii=False)))
            db.commit()
        finally:
            db.close()
        self.thread = threading.Thread(target=self._write, daemon=True)
        self.thread.start()

    def _offer(self, item):
        """仅做非阻塞入队；满队列明确标记不完整，不静默遗漏。"""
        try:
            self.queue.put_nowait(item)
        except queue.Full:
            self.error = "轨迹队列已满，部分记录缺失"

    def frame(self, identifier, data, flags, dlc=None):
        """传输层在收发边界调用；Tx表示驱动接受，不表示设备写入成功。"""
        try:
            raw = pack_frame((time.monotonic_ns()-self.begin)//1000, identifier, data, flags, dlc)
            self._offer(("frame", raw))
        except Exception:
            self.error = "收到无法编码的CAN帧，详细轨迹不完整"

    def step(self, name, detail="", *, phase=True):
        """业务服务调用；重试与异常归属到最近一次真实执行步骤。"""
        if phase:
            self.last_step = name
        self._offer(("step", ((time.monotonic_ns()-self.begin)//1000, name, str(detail)[:2000])))

    def mark_incomplete(self, reason):
        """驱动明确报告丢帧时调用；不把只记录到的子集宣称为完整抓包。"""
        self.error = str(reason)[:1000]

    def close(self, success, reason=""):
        """CAN关闭后调用，等待已入队数据落盘；写入故障通过capture_error如实报告。"""
        self.result = "SUCCESS" if success else "FAILED"
        self.reason = str(reason)[:4000]
        self.stop.set()
        self.thread.join()
        if self.error:
            db = None
            try:
                db = connect_database(self.request.database_path, self.request.database_key)
                db.execute("""UPDATE trace_tasks SET result=?,finished_at=?,actual_seconds=?,
                    failure_step=?,failure_reason=?,complete=0,capture_error=?,frame_count=(
                    SELECT COALESCE(SUM(frame_count),0) FROM trace_chunks WHERE task_id=?)
                    WHERE task_id=?""", (self.result,time.time(),(time.monotonic_ns()-self.begin)/1e9,
                    None if success else self.last_step,self.reason or None,self.error,self.task_id,self.task_id))
                db.commit()
            except Exception:
                pass  # 下次启动按INTERRUPTED恢复；不能伪造完整轨迹。
            finally:
                if db is not None:
                    db.close()
        return self.error

    def context(self, values):
        """业务层补充本次实测UID/版本快照；仅更新当前任务，不触碰旧任务。"""
        self._offer(("context", values))

    def _write(self):
        """唯一写线程批量提交；块文件先fsync，再提交数据库清单，避免声明不存在的块。"""
        db = None
        raw = bytearray()
        chunk = step = block_count = 0
        last_flush = time.monotonic()
        try:
            db = connect_database(self.request.database_path, self.request.database_key)
            def flush():
                """最多约32KiB/0.25秒一块；加密上下文固定绑定归属与任务。"""
                nonlocal chunk, block_count, last_flush
                if raw:
                    aad = f"{self.request.owner_id}:{self.task_id}:{chunk}"
                    blob = seal(self.request.database_key, bytes(raw), aad)
                    if chunk >= 2048 or self.used_bytes + len(blob) > limit_bytes():
                        raise ValueError("详细轨迹达到容量上限")
                    # 每任务只用一个追加文件，避免0.25秒一个小文件浪费NTFS簇和目录项。
                    path = self.root / "frames.enc"
                    with path.open("ab") as stream:
                        offset = stream.tell()
                        stream.write(blob)
                        stream.flush()
                        os.fsync(stream.fileno())
                    db.execute("INSERT INTO trace_chunks VALUES(?,?,?,?,?,?,?)",
                               (self.task_id, chunk, block_count, hashlib.sha256(blob).hexdigest(),
                                len(blob), offset, hashlib.sha256(raw).hexdigest()))
                    self.used_bytes += len(blob)
                    chunk += 1
                    raw.clear()
                    block_count = 0
                db.commit()
                last_flush = time.monotonic()
            while not self.stop.is_set() or not self.queue.empty():
                try:
                    kind, item = self.queue.get(timeout=0.1)
                except queue.Empty:
                    if time.monotonic()-last_flush >= 0.25:
                        flush()
                    continue
                if kind == "frame":
                    raw.extend(item)
                    self.count += 1
                    block_count += 1
                elif kind == "context":
                    current = json.loads(db.execute("SELECT context_json FROM trace_tasks WHERE task_id=?",
                                                   (self.task_id,)).fetchone()[0])
                    current.update(item)
                    db.execute("UPDATE trace_tasks SET context_json=? WHERE task_id=?",
                               (json.dumps(current, ensure_ascii=False), self.task_id))
                else:
                    db.execute("INSERT INTO trace_steps VALUES(?,?,?,?,?)",
                               (self.task_id, step, *item))
                    step += 1
                if len(raw) >= 32768 or time.monotonic()-last_flush >= 0.25:
                    flush()
            flush()
            db.execute("""UPDATE trace_tasks SET finished_at=?,actual_seconds=?,result=?,
                failure_step=?,failure_reason=?,frame_count=?,complete=?,capture_error=?
                WHERE task_id=?""", (time.time(), (time.monotonic_ns()-self.begin)/1e9,
                self.result, None if self.result == "SUCCESS" else self.last_step,
                self.reason or None, self.count, int(not self.error), self.error or None, self.task_id))
            db.commit()
        except Exception as exc:
            self.error = "轨迹写入失败：" + type(exc).__name__
            if db is not None:
                try:
                    db.rollback()
                    db.execute("UPDATE trace_tasks SET capture_error=? WHERE task_id=?",
                               (self.error, self.task_id))
                    db.commit()
                except Exception:
                    pass
        finally:
            if db is not None:
                db.close()
