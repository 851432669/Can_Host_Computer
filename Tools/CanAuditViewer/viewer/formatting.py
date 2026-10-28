"""只负责中文标签与北京时间展示；原始存储值不回写数据库。"""
from datetime import datetime, timedelta, timezone
import json
from app.domain.version import format_version_code

LABELS = {
    "computer_id":"执行电脑ID",
    "started_at_bjt":"开始时间（北京时间）", "finished_at_bjt":"结束时间（北京时间）",
    "connected_at_bjt":"连接时间（北京时间）", "disconnected_at_bjt":"断开时间（北京时间）",
    "occurred_at_bjt":"发生时间（北京时间）", "captured_at_bjt":"快照时间（北京时间）",
    "upgrade_id":"烧录编号", "session_id":"连接编号", "task_id":"任务编号",
    "operator_username":"操作账号", "username":"账号", "result":"结果",
    "started_epoch_ms":"开始时间", "finished_epoch_ms":"结束时间",
    "connected_epoch_ms":"连接时间", "disconnected_epoch_ms":"断开时间",
    "occurred_epoch_ms":"发生时间", "duration_seconds":"烧录耗时(s)",
    "actual_seconds":"实际尝试耗时(s)", "firmware_file_name":"固件名称",
    "firmware_file_size":"文件大小(字节)", "firmware_file_format":"文件格式",
    "firmware_path":"固件路径", "firmware_sha256":"固件SHA256",
    "firmware_crc32":"固件CRC32", "firmware_app_version_code":"固件版本编码",
    "app_version_code":"App版本编码", "key_id":"固件密钥指纹",
    "failed_command_code":"失败命令(开发诊断)", "failed_status_code":"失败状态(开发诊断)",
    "failure_reason":"失败原因", "failure_step":"失败步骤", "operation":"操作",
    "stm32_uid":"设备UID", "device_name":"设备名", "stm32_flash_kb":"Flash(KB)",
    "interface_name":"CAN适配器", "backend":"驱动类型", "channel":"通道",
    "bitrate":"波特率(bit/s)", "mode_at_connect":"连接时模式",
    "disconnect_reason":"断开原因", "adapter_info":"适配器信息",
    "started_at":"开始时间", "finished_at":"结束时间", "frame_count":"报文数量",
    "complete":"采集完整", "capture_error":"采集异常", "synced":"已同步",
    "details_purged":"明细已清理", "event_type":"事件类型",
    "sequence":"序号", "elapsed_us":"相对时间(微秒)", "name":"步骤",
    "detail":"说明", "context_json":"上下文JSON", "details_json":"事件JSON",
    "stored_bytes":"密文大小", "stored_offset":"文件偏移", "sha256":"块SHA256",
    "cloud_synced":"云端已同步",
}
RESULTS = {"SUCCESS":"成功", "SUCCEEDED":"成功", "FAILED":"失败",
           "INTERRUPTED":"中断", "RUNNING":"进行中/尚未收尾"}
OPERATIONS = {"flash":"烧录", "rollback":"回滚", "reset":"复位到Boot",
              "jump":"运行App", "session":"CAN连接会话"}

def label(field):
    """保留原字段名，工程师可直接对照数据库及代码。"""
    return LABELS.get(field, field)

def display_value(field, value, row=None):
    """统一北京时间，失败不显示-1；未知实际耗时不能伪造为0秒。"""
    if field in ("duration_seconds", "actual_seconds") and (row or {}).get("result") in ("FAILED", "INTERRUPTED"):
        if field == "duration_seconds":
            return "失败" if row["result"] == "FAILED" else "中断"
    if value is None:
        return "--"
    if field in ("result",):
        return RESULTS.get(value, str(value))
    if field == "operation":
        return OPERATIONS.get(value, str(value))
    if field in ("app_version_code", "firmware_app_version_code"):
        try:
            return f"{format_version_code(int(value))}（编码{value}）"
        except (TypeError, ValueError):
            return str(value)
    if field in ("complete", "synced", "cloud_synced", "details_purged"):
        return "是" if value else "否"
    if field.endswith("_epoch_ms") or field in ("started_at", "finished_at"):
        try:
            seconds = float(value) / (1000 if field.endswith("_epoch_ms") else 1)
            return datetime.fromtimestamp(seconds, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError, OverflowError):
            return str(value)
    if field.endswith("_at_bjt") or field in ("connected_at_bjt", "disconnected_at_bjt"):
        try:
            return datetime.fromisoformat(str(value)).astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return str(value)
    return str(value)

def readable_summary(data, warning=""):
    """汇总所有关联对象的标量字段；复杂上下文在完整字段页原样展示。"""
    lines = [warning] if warning else []
    for title, row in data.items():
        if not isinstance(row, dict) or title == "完整任务":
            continue
        if title == "当前记录" and any(row == data.get(k) for k in ("烧录记录", "连接会话")):
            continue
        lines.extend(("", "【" + title + "】"))
        for name, value in row.items():
            if name.endswith("_epoch_ms") and name.removesuffix("_epoch_ms") + "_at_bjt" in row:
                continue
            if not name.endswith("_json") and not isinstance(value, (dict, list)):
                lines.append(f"{label(name)}：{display_value(name, value, row)}")
    return "\n".join(lines).strip()

def raw_json(value):
    """只做格式化；不将JSON、HTML或历史错误描述作为可执行内容。"""
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)
