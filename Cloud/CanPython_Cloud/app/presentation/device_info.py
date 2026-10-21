"""设备卡片的纯文字格式化；保留旧状态原文，界面不展示Primary内部名称。"""
import re

from ..domain.version import format_version_code
from ..domain.protocol import APP_PRIMARY_ADDRESS, APP_MAX_SIZE
from ..devices.targets import F103_NAME


def mode_fields(raw: str) -> tuple[str, str]:
    """卡片文本桥接调用；分离模式、回退提示和App版本，不改变协议判断原文。"""
    text = raw.removeprefix("当前状态：").removeprefix("当前模式/App：")
    version = re.search(r"版本\s+([0-9]+_[0-9]+_[0-9]+)", text)
    if text.startswith("App"):
        note = re.search(r"（[^）]+）", text)
        mode = "App" + (note.group(0) if note else "")
    elif text.startswith("Boot"):
        mode = "Boot"
    else:
        mode = text or "未知"
    return mode, version.group(1) if version else "--"


def device_version(info: dict) -> str:
    """卡片更新快照时调用；无版本字段时不把0当作正式版本。"""
    result = format_version_code(info.get("app_version_code"))
    return "--" if result == "未知" else result


def device_details() -> str:
    """由共享设备卡片调用；只展示当前上位机支持的分区配置，不改变底层校验。"""
    return (f"上位机配置：{F103_NAME} Primary/Secondary Swap，"
            f"HEX运行基址0x{APP_PRIMARY_ADDRESS:08X}，App上限{APP_MAX_SIZE // 1024}KB")

