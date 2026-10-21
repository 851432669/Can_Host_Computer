"""本次烧写的设备快照校验；协议和存储层共用，不依赖GUI、CAN句柄或SQLite。"""
import re
from ..devices.targets import assess_device


def validate_flash_identity(info: dict) -> dict:
    """烧录前及入库前调用；拒绝缺失或伪空UID，返回独立字典，不从历史记录补字段。"""
    value = dict(info)
    uid = str(value.get("uid") or "").upper()
    if not re.fullmatch(r"[0-9A-F]{24}", uid) or uid in ("0" * 24, "F" * 24):
        raise ValueError("STM32的UID未完整读取")
    for field in ("flash_kb", "protocol_version", "hardware_major", "hardware_minor", "app_version_code"):
        if type(value.get(field)) is not int:
            raise ValueError("STM32设备信息读取不完整")
    if value["flash_kb"] <= 0:
        raise ValueError("STM32的Flash容量未正确读取")
    if not all(0 <= value[field] <= 255 for field in ("hardware_major", "hardware_minor")):
        raise ValueError("STM32硬件版本字段无效")
    if not 0 <= value["app_version_code"] <= 0xFFFFFFFF:
        raise ValueError("STM32的App版本字段无效")
    # 首次安装时App版本允许为0；UID、Flash及协议仍必须真实完整。
    reason = assess_device(value).reason
    if reason:
        raise ValueError(reason)
    if value["protocol_version"] not in (1, 2):
        raise ValueError("STM32设备信息协议不受支持")
    value["uid"] = uid
    return value

