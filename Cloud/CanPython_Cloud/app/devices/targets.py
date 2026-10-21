"""目标设备配置和兼容性判断；供GUI调用，不依赖Qt、CAN句柄或服务器。"""
from dataclasses import dataclass

AUTO_TARGET = "auto"
F103_NAME = "STM32F103CBT6"
F103_TARGET = "stm32f103cbt6"
C542_TARGET = "stm32c542rct6"


@dataclass(frozen=True)
class TargetOption:
    """一个可选择的升级配置；supported为False时禁止恢复或绕过禁用项。"""
    key: str
    label: str
    supported: bool = True


TARGET_OPTIONS = (
    TargetOption(AUTO_TARGET, "自动识别（推荐）"),
    TargetOption(F103_TARGET, F103_NAME),
    TargetOption(C542_TARGET, "STM32C542RCT6（待适配）", False),
)


@dataclass(frozen=True)
class DeviceAssessment:
    """区分真实型号与旧协议兼容提示；reason非空时控制器应阻止写操作。"""
    model: str = "未识别"
    product: str = "旧协议未提供"
    reason: str = ""
    legacy: bool = False


def supported_target(key: str) -> bool:
    """设置恢复和连接校验调用；未知配置不能偷偷套用F103地址。"""
    return any(option.key == key and option.supported for option in TARGET_OPTIONS)


def assess_device(info: dict, selected: str = AUTO_TARGET,
                  simulated: bool = False) -> DeviceAssessment:
    """只根据明确字段校验；UID、App版本及Flash容量都不能证明芯片完整型号。"""
    if not supported_target(selected):
        return DeviceAssessment(reason="当前设备配置尚未适配，不能执行烧录、切换或复位。")
    reported = str(info.get("mcu_model") or "").strip()
    product = str(info.get("product_id") or "旧协议未提供")
    if reported and reported.upper() != F103_NAME:
        return DeviceAssessment(reported, product,
                                "当前程序仅支持STM32F103CBT6升级流程，查询到的设备型号不匹配。")
    try:
        capacity = int(info.get("flash_kb") or 0)
        protocol = int(info.get("protocol_version") or 0)
    except (ValueError, TypeError):
        return DeviceAssessment(reported or "信息异常", product, "设备信息无效，请重新连接后查询。")
    if capacity and capacity != 128:
        return DeviceAssessment(reported or "非F103CBT6兼容配置", product,
                                f"设备返回Flash容量为{capacity}KB，与当前128KB配置不符。")
    if protocol and protocol not in (1, 2):
        return DeviceAssessment(reported or "协议未适配", product,
                                "设备信息协议尚未适配，不能直接使用F103烧录流程。")
    if simulated:
        return DeviceAssessment(f"{F103_NAME}（模拟）", "模拟设备")
    if reported:
        return DeviceAssessment(reported, product)
    if capacity == 128 and protocol in (1, 2):
        return DeviceAssessment(F103_NAME, product, legacy=True)
    return DeviceAssessment()

