"""自检子进程层：分开捕获stdout/stderr，只返回有限诊断，不自动重试。"""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess

TIMEOUT_SECONDS = 60
MAX_OUTPUT_BYTES = 16384


class SmokeFailure(ValueError):
    """保留本次失败的非敏感输出，交给上层报告；不把诊断流当成功标识。"""
    def __init__(self, message, result):
        """只保存诊断结果，上层决定停止发布，不在异常中隐式重试。"""
        super().__init__(message)
        self.result = result


@contextmanager
def _quiet_crash_dialogs():
    """仅当前发布进程临时设置子进程继承模式，崩溃仍非零失败，不改系统配置。"""
    previous = None
    if os.name == "nt":
        import ctypes
        previous = ctypes.windll.kernel32.SetErrorMode(0x8003)
    try:
        yield
    finally:
        if previous is not None:
            ctypes.windll.kernel32.SetErrorMode(previous)


def _decode(value):
    """兼容冻结程序的UTF8/Windows本地控制台编码，标识本身只使用ASCII。"""
    try:
        return (value or b"").decode("utf-8").strip()
    except UnicodeDecodeError:
        return value.decode("mbcs" if os.name == "nt" else "utf-8", errors="replace").strip()


def run_check(executable, argument, environment):
    """只执行上层已限定的构建产物；管道隔离两个输出流，超时停止精确PID树。"""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = {"argument": argument, "exit_code": None, "output": "", "stderr": ""}
    try:
        with _quiet_crash_dialogs():
            process = subprocess.Popen([str(executable), argument], cwd=executable.parent,
                env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
    except OSError as exc:
        result["stderr"] = str(exc)[:2048]
        raise SmokeFailure("发行 EXE 无法启动，禁止发布", result) from exc
    timed_out = False
    try:
        output, errors = process.communicate(timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        timed_out = True
        if os.name == "nt" and process.poll() is None:
            killer = Path(environment["SystemRoot"]) / "System32/taskkill.exe"
            try:
                subprocess.run([str(killer), "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=flags, timeout=10, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            process.kill()
        try:
            output, errors = process.communicate(timeout=10)
        except subprocess.TimeoutExpired as exc:
            result["timed_out"] = True
            raise SmokeFailure("自检进程超时且输出未结束，禁止发布", result) from exc
    result.update(exit_code=process.returncode, output=_decode(output[-MAX_OUTPUT_BYTES:]),
                  stderr=_decode(errors[-MAX_OUTPUT_BYTES:]), timed_out=timed_out)
    if timed_out:
        raise SmokeFailure("发行 EXE 自检超时，已请求停止本次进程树，禁止发布", result)
    if len(output) > MAX_OUTPUT_BYTES or len(errors) > MAX_OUTPUT_BYTES:
        raise SmokeFailure("发行 EXE 自检输出异常，禁止发布", result)
    if process.returncode != 0:
        raise SmokeFailure(f"发行 EXE 自检失败，退出码 {process.returncode}，禁止发布", result)
    return result
