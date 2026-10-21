"""python-can 硬件适配器。

只有本模块负责根据接口、通道和波特率创建 CAN Bus。以后增加厂商 SDK 或虚拟
CAN 时，不需要修改 GUI 和升级业务代码。
"""

from __future__ import annotations

import can

from ..domain.protocol import CAN_ID_APP_RESPONSE, CAN_ID_RESPONSE, BootloaderError
from .zlg_zcan import ZLG_DEVICE_TYPES, ZlgZCanBus


def open_can_bus(interface: str, channel: str, bitrate: int) -> can.BusABC:
    """打开只接收 Boot/App 应答帧的 CAN 总线。"""
    filters = [
        {"can_id": CAN_ID_RESPONSE, "can_mask": 0x7FF, "extended": False},
        {"can_id": CAN_ID_APP_RESPONSE, "can_mask": 0x7FF, "extended": False},
    ]
    try:
        if interface == "virtual":
            # Virtual CAN 和真实适配器共用业务流程，但只把帧交给软件设备模型。
            from ..simulation.bus import SimulatedCanBus
            return SimulatedCanBus(channel, can_filters=filters)
        if interface in ZLG_DEVICE_TYPES:
            return ZlgZCanBus(
                interface=interface,
                channel=channel,
                bitrate=bitrate,
                can_filters=filters,
            )
        return can.Bus(
            interface=interface,
            channel=channel,
            bitrate=bitrate,
            can_filters=filters,
        )
    except Exception as exc:
        raise BootloaderError(f"打开 CAN 硬件失败：{exc}") from exc
