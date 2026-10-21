"""审计设备名称快照及历史格式；UI与数据库共用，不依赖服务器或Qt。"""
from ..devices.targets import F103_NAME


def ensure_device_name_column(connection) -> None:
    """建表后调用；只追加可空列，原数据库及全部通道记录保留。"""
    columns = {row[1] for row in connection.execute("PRAGMA table_info(connection_sessions)")}
    if "device_name" not in columns:
        connection.execute("ALTER TABLE connection_sessions ADD COLUMN device_name TEXT")


def audit_device_name(info: dict, interface_name: str = "") -> str:
    """连接会话创建时调用；名称来自目标配置或明确字段，不宣称UID能识别完整料号。"""
    explicit = str(info.get("device_name") or info.get("mcu_model") or "").strip()
    if explicit:
        return explicit
    capacity = info.get("flash_kb")
    if capacity not in (None, 0, 128):
        return "未知设备"
    return F103_NAME + ("（模拟）" if interface_name == "Virtual CAN" else "")


def historical_device_name(stored: str | None, capacity=None, interface_name: str = "") -> str:
    """查询旧记录时兼容缺列时期的数据；不重写历史内容，非128KB记录不冒认F103。"""
    return stored or audit_device_name({"flash_kb": capacity}, interface_name)

