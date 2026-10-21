"""烧录前只读检查；由OperationWorker在当前CAN句柄上调用，不使用界面缓存。"""
import logging
from ..domain.flash_identity import validate_flash_identity
from ..domain.protocol import BootloaderError


def read_flash_identity(host) -> tuple[str, dict]:
    """实时读取模式、UID、容量和版本；短暂模式切换可重查，失败绝不进入擦写流程。"""
    for _ in range(3):
        try:
            mode = str(host.detect_current_slot())
            if not mode.startswith(("Boot 模式", "App 模式")):
                raise ValueError("STM32当前模式未识别")
            info = validate_flash_identity(host.get_device_info(mode))
            info["can_channel_info"] = str(getattr(host.bus, "channel_info", ""))
            # 上电自动跳App期间，设备信息查询可能已经从Boot转到App应答。
            if info.get("source") == "App" and mode.startswith("Boot"):
                mode = "App 模式"
            return mode, info
        except Exception as exc:
            logging.getLogger("stm32_can_upgrade").warning("烧录前设备查询未完成：%s", exc)
    raise BootloaderError(
        "本次尚未开始烧录：未能完整读取STM32的UID和硬件信息。"
        "请确认STM32供电稳定、CAN通道及波特率正确，等待状态正常后重新烧录。")

