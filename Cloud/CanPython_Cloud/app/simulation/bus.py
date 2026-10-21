"""虚拟 CAN 总线：向现有 CanTransport 提供兼容 python-can 的收发接口。"""
from queue import Queue, Empty
from threading import Lock
import time

import can

from .context import simulation_data_dir, SCENARIOS
from .device import SimulatedDevice

_devices = {}
_registry_lock = Lock()


class SimulatedCanBus(can.BusABC):
    """通过 Virtual CAN 下拉选项打开；实际烧录服务仍复用现有协议。"""

    def __init__(self, channel: str, can_filters=None) -> None:
        """总线实例拥有独立应答队列，设备状态按模拟目录跨实例共享。"""
        super().__init__(channel=channel, can_filters=can_filters)
        channel = "正常流程" if channel == "CAN1" else channel
        if channel not in SCENARIOS:
            raise can.CanError("未知模拟测试场景")
        self.scenario = channel
        self.channel_info = f"软件模拟 STM32 / {channel}"
        self._rx = Queue()
        self._broken = False
        directory = simulation_data_dir().resolve()
        with _registry_lock:
            if directory not in _devices:
                _devices[directory] = SimulatedDevice(directory)
            self.device = _devices[directory]

    def send(self, msg, timeout=None) -> None:
        """把真实上位机帧交给设备模型，再将模型应答放回本总线队列。"""
        if self._broken or self._is_shutdown:
            raise can.CanError("模拟连接已中断，请断开并重新连接模拟设备")
        answer = self.device.handle(msg.arbitration_id, bytes(msg.data), self.scenario)
        if answer == "disconnect":
            self._broken = True
            raise can.CanError("模拟设备在下载中断电，已保留断点；重新连接后可续传")
        if answer:
            response_id, data = answer
            self._rx.put(can.Message(timestamp=time.time(), arbitration_id=response_id,
                                     is_extended_id=False, data=data))

    def _recv_internal(self, timeout):
        """由 python-can 的 recv 调用，遵守请求超时及非阻塞清空队列语义。"""
        try:
            return self._rx.get(timeout=timeout), False
        except Empty:
            return None, False

    def shutdown(self) -> None:
        """释放软件总线句柄，不清除虚拟设备版本及已提交下载断点。"""
        super().shutdown()
