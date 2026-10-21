"""设备诊断业务：GUI工作线程调用，复用同一个CAN主机，禁止并行打开硬件。"""
import time

from ..domain.diagnostics import CMD_DIAGNOSTIC, CMD_DIAGNOSTIC_ACTION, GROUP_FIELDS
from ..domain.protocol import CAN_ID_APP_COMMAND, CAN_ID_APP_RESPONSE, BootloaderError


class DeviceDiagnostics:
    """读取 App 锁存快照；EEPROM 写验只能由用户明确确认后调用。"""

    def __init__(self, host):
        """工作线程注入已打开的主机；本服务不持有额外句柄。"""
        self.host = host

    def _part(self, field: int) -> int:
        """逐片查询并核对回包编号，避免把其他查询的应答当成当前数据。"""
        self.host._discard_rx()
        status, sequence, value = self.host._request(
            CAN_ID_APP_COMMAND, bytes((CMD_DIAGNOSTIC, field)), CMD_DIAGNOSTIC,
            response_id=CAN_ID_APP_RESPONSE, timeout=0.4, retries=2)
        if status or sequence != field:
            raise BootloaderError("设备诊断返回异常，请确认App固件支持诊断协议并重新查询。")
        return value

    def _ensure_app(self) -> None:
        """每次执行前重新判断模式，不依赖GUI可能滞后的缓存。"""
        mode = self.host.detect_current_slot(timeout=0.25)
        if not mode.startswith("App 模式"):
            raise BootloaderError("请先运行App，再查询设备模块；Boot模式不启动这些模块。")

    def read(self, group: str = "all") -> dict:
        """读取一个或全部模块；0号字段锁存快照，所有字段属于同一采集时刻。"""
        self._ensure_app()
        groups = tuple(GROUP_FIELDS) if group == "all" else (group,)
        if any(name not in GROUP_FIELDS for name in groups):
            raise ValueError("未知的诊断模块")
        try:
            if self._part(0) != 1:
                raise BootloaderError("当前App诊断协议版本不兼容，请更新App。")
            fields = sorted({1} | {part for name in groups for part in GROUP_FIELDS[name]})
            values = {field: self._part(field) for field in fields}
        except BootloaderError as exc:
            raise BootloaderError(
                "设备诊断查询失败。请确认已烧录支持诊断的新App、STM32已正常供电且CAN连接正常。"
                "若刚启动，请稍后重新查询。") from exc
        return {"groups": groups, "values": values,
                "simulated": "软件模拟" in str(getattr(self.host.bus, "channel_info", ""))}

    def test_eeprom(self) -> dict:
        """只写最后128字节保留区，单次提交不重试，轮询真实结果而非伪造成功。"""
        self._ensure_app()
        if self._part(0) != 1:
            raise BootloaderError("当前App不支持设备诊断。")
        self.host._discard_rx()
        status, sequence, _ = self.host._request(
            CAN_ID_APP_COMMAND, bytes((CMD_DIAGNOSTIC_ACTION, 1, 0xA5)),
            CMD_DIAGNOSTIC_ACTION, response_id=CAN_ID_APP_RESPONSE,
            timeout=0.5, retries=1)
        if status or sequence != 1:
            raise BootloaderError("EEPROM写验未启动，设备可能忙或存储器不可用。请稍后重试。")
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            self._part(0)
            result = self._part(36)
            if result == 2:
                return self.read("eeprom")
            if result == 3:
                raise BootloaderError("EEPROM写入或回读校验失败，请检查供电、SPI接线及写保护。")
            time.sleep(0.05)
        raise BootloaderError("EEPROM写验未在规定时间完成，请重新查询结果，勿连续写入。")

