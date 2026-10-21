"""账号日志的单写进程锁，防止第二个实例误把仍在烧录的任务恢复为异常中断。"""
import os

def acquire_lock(directory):
    """GUI打开账号库时持有；导出与CAN后台连接不重复申请该锁。"""
    stream = (directory / "writer.lock").open("a+b")
    try:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return stream
    except OSError as exc:
        stream.close()
        raise ValueError("该账号已在另一个程序中使用，请先关闭另一个窗口再登录。") from exc
