"""Virtual CAN 的状态目录与模型计时，普通 GUI 直接调用，无需独立启动模式。"""
import os
from pathlib import Path

SCENARIOS = ("正常流程", "传输中断（一次，可续传）", "CRC校验失败",
             "安全认证失败", "App启动确认失败", "回滚中模拟掉电")


def simulation_data_dir() -> Path:
    """虚拟总线调用；状态放在单独子目录，不改动真实设备数据或全局运行模式。"""
    override = os.environ.get("CAN_UPGRADE_DATA_DIR")
    base = Path(override) if override else Path(
        os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    ) / "STM32CANUpgrade"
    return base / "virtual_can" / os.environ.get("CAN_VIRTUAL_EDITION", "LOCAL")


def duration(seconds: float) -> float:
    """供虚拟设备的交换与确认计时，自动测试可显式关闭等待时间。"""
    return 0.0 if os.environ.get("CAN_SIMULATION_FAST") == "1" else seconds
