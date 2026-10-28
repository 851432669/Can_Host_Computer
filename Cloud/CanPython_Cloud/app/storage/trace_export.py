"""直接导出ASC报文，保留旧诊断包内部接口；导出明文须由用户确认。"""
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import zipfile
import can
from .trace_reader import task_detail, iter_frames

class BeijingASCWriter(can.ASCWriter):
    """ASC日期固定为任务开始的北京时间，避免服务器UTC环境生成错误的日期头。"""
    def __init__(self, stream, started_at):
        self.measurement_start = datetime.fromtimestamp(started_at, timezone(timedelta(hours=8)))
        super().__init__(stream)
        self.log_event("Task start", started_at)

    def _format_header_datetime(self, _dt):
        """ASC标准格式保持不变，仅统一日期来源与时区。"""
        return super()._format_header_datetime(self.measurement_start)

def write_asc(store, task, stream):
    """两种导出共用逐块认证读取，保留原始方向、帧标志及相对时间。"""
    logger = BeijingASCWriter(stream, task["started_at"])
    try:
        for elapsed, identifier, flags, payload, dlc in iter_frames(store, task):
            logger(can.Message(timestamp=task["started_at"]+elapsed/1e6,
                arbitration_id=identifier, data=payload, dlc=dlc, channel=0,
                is_rx=not bool(flags & 1), is_extended_id=bool(flags & 2),
                is_error_frame=bool(flags & 4), is_remote_frame=bool(flags & 8),
                is_fd=bool(flags & 16), bitrate_switch=bool(flags & 32),
                error_state_indicator=bool(flags & 64)))
    finally:
        logger.stop()

def export_asc(store, task_id, target):
    """界面确认后直接导出单个ASC；拒绝覆盖，异常只删除本次创建的半成品。"""
    task = task_detail(store, task_id)
    path, created = Path(target), False
    try:
        with path.open("x", encoding="ascii", newline="") as stream:
            created = True
            write_asc(store, task, stream)
    except Exception:
        if created:
            path.unlink(missing_ok=True)
        raise
    return path

def export_bundle(store, task_id, target):
    """权限已验证的GUI调用；失败删除不完整输出，不改变原始加密数据。"""
    task = task_detail(store, task_id)
    path = Path(target)
    # 用户另存路径由文件对话框确认；本函数拒绝覆盖现存文件。
    try:
        with path.open("xb") as output, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            summary = {key: value for key, value in task.items() if key not in ("steps", "chunks", "owner_id")}
            bjt = timezone(timedelta(hours=8))
            summary["started_at_bjt"] = datetime.fromtimestamp(task["started_at"], bjt).strftime("%Y/%m/%d %H:%M:%S")
            archive.writestr("summary.json", json.dumps(summary, ensure_ascii=False, indent=2))
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer)
            writer.writerow(("序号","相对时间(us)","步骤","说明"))
            for step in task["steps"]:
                # 防止Excel将不可信描述作为公式执行。
                values = [step["sequence"],step["elapsed_us"],step["name"],step["detail"]]
                writer.writerow([("'" + v) if isinstance(v,str) and
                    (v.startswith(("\t","\r","\n")) or v.lstrip().startswith(("=","+","-","@"))) else v for v in values])
            archive.writestr("steps.csv", "\ufeff" + buffer.getvalue())
            with archive.open("can.asc", "w") as raw:
                stream = io.TextIOWrapper(raw, encoding="ascii", newline="")
                write_asc(store, task, stream)
            archive.writestr("README.txt",
                "北京时间 UTC+08:00；ASC使用标准格式，报文时间来源为主机采集时刻。\n"
                "ASC通道1对应summary.context.channel；Tx仅表示驱动接受发送，不代表设备写入成功。\n"
                "只采集本工具任务期间收到/发送的帧，不是整条总线的完整抓包。\n"
                "完整性：" + ("完整" if task["complete"] else "不完整，可能异常退出或采集丢失") +
                "\n本ZIP未加密，请妥善保管；不包含密码、令牌或固件密钥原文。")
    except FileExistsError:
        raise
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path
