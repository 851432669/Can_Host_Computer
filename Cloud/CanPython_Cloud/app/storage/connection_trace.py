"""逻辑CAN连接会话归档；连接/断开是独立事实，不能事后改写已完成的烧录任务。"""
import json

def archive_connection(store, session_id):
    """会话关闭后生成独立诊断任务，供本地读取及Cloud补传；不伪造空闲轮询帧。"""
    if store.scope is None:
        return
    cursor = store.connection.execute("SELECT * FROM connection_sessions WHERE session_id=?", (session_id,))
    row = cursor.fetchone()
    if row is None:
        return
    session = dict(zip([column[0] for column in cursor.description], row))
    if session["disconnected_epoch_ms"] is None:
        return
    interrupted = session["disconnect_reason"] == "上位机异常退出或电脑断电"
    started = session["connected_epoch_ms"] / 1000
    finished = session["disconnected_epoch_ms"] / 1000
    elapsed = max(0, int((finished-started)*1e6))
    context = {"session":session, "channel":session["channel"],"bitrate":session["bitrate"],
               "backend":session["backend"],"disconnect_time_is_recovery":interrupted}
    store.connection.execute("""INSERT OR IGNORE INTO trace_tasks(
        task_id,operation,owner_id,username,started_at,finished_at,actual_seconds,
        result,complete,context_json) VALUES(?,'session',?,?,?,?,?,?,1,?)""",
        (session_id,store.scope.owner_id,store.scope.username,started,finished,
         None if interrupted else elapsed/1e6,"INTERRUPTED" if interrupted else "SUCCESS",
         json.dumps(context,ensure_ascii=False)))
    store.connection.execute("INSERT OR IGNORE INTO trace_steps VALUES(?,0,0,'CAN连接',?)",
        (session_id, session["interface_name"]))
    store.connection.execute("INSERT OR IGNORE INTO trace_steps VALUES(?,1,?,?,?)",
        (session_id,elapsed,"检测到上次异常结束" if interrupted else "CAN断开",session["disconnect_reason"] or ""))
    store.connection.commit()
