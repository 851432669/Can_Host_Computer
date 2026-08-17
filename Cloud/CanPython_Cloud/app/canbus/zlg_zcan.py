"""ZLG周立功64位ZCAN SDK的经典CAN适配层。

本模块依据工程内的zlgcan.h和《ZLGCAN接口函数使用手册》封装ZCAN_*接口，
并实现python-can的BusABC。GUI和升级业务只依赖BusABC，不直接操作ctypes。
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from pathlib import Path

import can


# zlgcan.h中的经典CAN设备类型以及实际物理通道数量。
ZLG_DEVICE_TYPES: dict[str, tuple[int, str, int]] = {
    "zlg_usbcan_i": (3, "USBCAN-I", 1),
    "zlg_usbcan_ii": (4, "USBCAN-II", 2),
    "zlg_usbcan_e_u": (20, "USBCAN-E-U", 1),
    "zlg_usbcan_2e_u": (21, "USBCAN-2E-U", 2),
    "zlg_usbcan_4e_u": (31, "USBCAN-4E-U", 4),
    # 8E-U暂不在GUI中展示，保留编号便于以后恢复。
    "zlg_usbcan_8e_u": (34, "USBCAN-8E-U", 8),
}

SUPPORTED_BITRATES = {100_000, 125_000, 250_000, 500_000, 800_000, 1_000_000}

STATUS_OK = 1
TYPE_CAN = 0
CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000
CAN_ID_MASK = 0x1FFFFFFF


class ZcanClassicConfig(ctypes.Structure):
    """定义 ZcanClassicConfig 对应的底层 C 数据结构映射。"""
    _fields_ = [
        ("acc_code", ctypes.c_uint32),
        ("acc_mask", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("filter", ctypes.c_uint8),
        ("timing0", ctypes.c_uint8),
        ("timing1", ctypes.c_uint8),
        ("mode", ctypes.c_uint8),
    ]


class ZcanFdConfig(ctypes.Structure):
    """定义 ZcanFdConfig 对应的底层 C 数据结构映射。"""
    _fields_ = [
        ("acc_code", ctypes.c_uint32),
        ("acc_mask", ctypes.c_uint32),
        ("abit_timing", ctypes.c_uint32),
        ("dbit_timing", ctypes.c_uint32),
        ("brp", ctypes.c_uint32),
        ("filter", ctypes.c_uint8),
        ("mode", ctypes.c_uint8),
        ("pad", ctypes.c_uint16),
        ("reserved", ctypes.c_uint32),
    ]


class ZcanConfigUnion(ctypes.Union):
    """定义 ZcanConfigUnion 对应的底层 C 数据结构映射。"""
    _fields_ = [("can", ZcanClassicConfig), ("canfd", ZcanFdConfig)]


class ZcanChannelInitConfig(ctypes.Structure):
    """定义 ZcanChannelInitConfig 对应的底层 C 数据结构映射。"""
    _anonymous_ = ("config",)
    _fields_ = [("can_type", ctypes.c_uint32), ("config", ZcanConfigUnion)]


class ZcanDeviceInfo(ctypes.Structure):
    """对应zlgcan.h中的ZCAN_DEVICE_INFO，用于校验实际硬件型号。"""

    _fields_ = [
        ("hw_version", ctypes.c_uint16),
        ("fw_version", ctypes.c_uint16),
        ("driver_version", ctypes.c_uint16),
        ("api_version", ctypes.c_uint16),
        ("irq_num", ctypes.c_uint16),
        ("can_num", ctypes.c_uint8),
        ("serial_number", ctypes.c_uint8 * 20),
        ("hardware_type", ctypes.c_uint8 * 40),
        ("reserved", ctypes.c_uint16 * 4),
    ]


class ZcanCanFrame(ctypes.Structure):
    """定义 ZcanCanFrame 对应的底层 C 数据结构映射。"""
    _fields_ = [
        ("can_id", ctypes.c_uint32),
        ("can_dlc", ctypes.c_uint8),
        ("pad", ctypes.c_uint8),
        ("reserved0", ctypes.c_uint8),
        ("reserved1", ctypes.c_uint8),
        ("data", ctypes.c_uint8 * 8),
    ]


class ZcanTransmitData(ctypes.Structure):
    """定义 ZcanTransmitData 对应的底层 C 数据结构映射。"""
    _fields_ = [("frame", ZcanCanFrame), ("transmit_type", ctypes.c_uint32)]


class ZcanReceiveData(ctypes.Structure):
    """定义 ZcanReceiveData 对应的底层 C 数据结构映射。"""
    _fields_ = [("frame", ZcanCanFrame), ("timestamp", ctypes.c_uint64)]


class ZcanChannelErrorInfo(ctypes.Structure):
    """定义 ZcanChannelErrorInfo 对应的底层 C 数据结构映射。"""
    _fields_ = [
        ("error_code", ctypes.c_uint32),
        ("passive_error_data", ctypes.c_uint8 * 3),
        ("arbitration_lost_data", ctypes.c_uint8),
    ]


_DLL_DIRECTORY_HANDLES: list[object] = []


def _candidate_dll_paths() -> list[Path]:
    """返回环境变量、源码运行和PyInstaller运行时的64位DLL候选路径。"""
    paths: list[Path] = []
    override = os.environ.get("ZLG_ZCAN_DLL")
    if override:
        paths.append(Path(override))
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    paths.append(bundle_root / "drivers" / "zlg" / "zlgcan_x64" / "zlgcan.dll")
    paths.append(
        Path(sys.executable).resolve().parent
        / "drivers" / "zlg" / "zlgcan_x64" / "zlgcan.dll"
    )
    paths.append(
        Path(__file__).resolve().parents[2]
        / "drivers" / "zlg" / "zlgcan_x64" / "zlgcan.dll"
    )
    return paths


def _load_zcan_library():
    """定位并加载 ZLG ZCAN 动态链接库。"""
    errors: list[str] = []
    checked: set[Path] = set()
    for path in _candidate_dll_paths():
        path = path.resolve()
        if path in checked:
            continue
        checked.add(path)
        if not path.is_file():
            continue
        try:
            # 厂商主库会继续动态加载kerneldlls，目录句柄必须保持到程序退出。
            if hasattr(os, "add_dll_directory"):
                _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(path.parent)))
                kernel_dir = path.parent / "kerneldlls"
                if kernel_dir.is_dir():
                    _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(kernel_dir)))
            return ctypes.WinDLL(str(path))
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    detail = "；".join(errors)
    if detail:
        detail = "；加载详情：" + detail
    raise can.CanInitializationError(
        "未找到或无法加载64位ZLG zlgcan.dll，请保留zlgcan_x64及其kerneldlls目录"
        f"{detail}"
    )


def _configure_api(library) -> None:
    """声明动态库函数签名，保证 ctypes 参数正确转换。"""
    uint = ctypes.c_uint32
    handle = ctypes.c_void_p
    library.ZCAN_OpenDevice.argtypes = (uint, uint, uint)
    library.ZCAN_OpenDevice.restype = handle
    library.ZCAN_CloseDevice.argtypes = (handle,)
    library.ZCAN_CloseDevice.restype = uint
    library.ZCAN_GetDeviceInf.argtypes = (handle, ctypes.POINTER(ZcanDeviceInfo))
    library.ZCAN_GetDeviceInf.restype = uint
    library.ZCAN_SetValue.argtypes = (handle, ctypes.c_char_p, ctypes.c_void_p)
    library.ZCAN_SetValue.restype = uint
    library.ZCAN_InitCAN.argtypes = (
        handle, uint, ctypes.POINTER(ZcanChannelInitConfig),
    )
    library.ZCAN_InitCAN.restype = handle
    library.ZCAN_StartCAN.argtypes = (handle,)
    library.ZCAN_StartCAN.restype = uint
    library.ZCAN_ResetCAN.argtypes = (handle,)
    library.ZCAN_ResetCAN.restype = uint
    library.ZCAN_ClearBuffer.argtypes = (handle,)
    library.ZCAN_ClearBuffer.restype = uint
    library.ZCAN_Transmit.argtypes = (
        handle, ctypes.POINTER(ZcanTransmitData), uint,
    )
    library.ZCAN_Transmit.restype = uint
    library.ZCAN_Receive.argtypes = (
        handle, ctypes.POINTER(ZcanReceiveData), uint, ctypes.c_int,
    )
    library.ZCAN_Receive.restype = uint
    library.ZCAN_ReadChannelErrInfo.argtypes = (
        handle, ctypes.POINTER(ZcanChannelErrorInfo),
    )
    library.ZCAN_ReadChannelErrInfo.restype = uint


def parse_zlg_channel(channel: str, channel_count: int) -> int:
    """把GUI的CAN1..CAN8转换成SDK使用的0起始通道编号。"""
    text = str(channel).strip().upper()
    try:
        index = int(text[3:]) - 1 if text.startswith("CAN") else int(text)
    except ValueError as exc:
        raise can.CanInitializationError(f"无效的ZLG通道：{channel!r}") from exc
    if not 0 <= index < channel_count:
        raise can.CanInitializationError(
            f"ZLG通道{channel!r}超出范围，该型号支持CAN1..CAN{channel_count}"
        )
    return index


def _device_text(buffer: ctypes.Array[ctypes.c_uint8]) -> str:
    """解码厂商固定长度的ASCII/GBK设备信息字段。"""
    raw = bytes(buffer).split(b"\0", 1)[0]
    return raw.decode("ascii", errors="replace").strip()


class ZlgZCanBus(can.BusABC):
    """通过64位zlgcan.dll访问ZLG经典CAN设备。"""

    def __init__(self, interface: str, channel: str, bitrate: int,
                 can_filters=None, device_index: int = 0, **kwargs) -> None:
        """初始化 ZlgZCanBus，保存依赖并建立默认状态。"""
        del kwargs
        try:
            device_type, model, channel_count = ZLG_DEVICE_TYPES[interface]
        except KeyError as exc:
            raise can.CanInitializationError(f"不支持的ZLG型号：{interface}") from exc
        if bitrate not in SUPPORTED_BITRATES:
            raise can.CanInitializationError(
                f"ZLG经典CAN暂不支持波特率{bitrate} bit/s"
            )

        self._model = model
        self._can_index = parse_zlg_channel(channel, channel_count)
        self._lock = threading.Lock()
        self._device_handle: int | None = None
        self._channel_handle: int | None = None
        super().__init__(channel=channel, can_filters=can_filters)

        try:
            self._library = _load_zcan_library()
            _configure_api(self._library)
            self._device_handle = self._library.ZCAN_OpenDevice(
                device_type, int(device_index), 0
            )
            if not self._device_handle:
                raise can.CanInitializationError(
                    f"打开ZLG {model}失败，请确认选择的型号、USB连接和设备驱动"
                )

            # OpenDevice的设备类型号由SDK分发，部分版本不会严格拒绝相近型号。
            # 用设备信息二次确认，防止把2E-U当成E-U初始化，导致通道或波特率异常。
            device_info = ZcanDeviceInfo()
            if self._library.ZCAN_GetDeviceInf(
                    self._device_handle, ctypes.byref(device_info)) == STATUS_OK:
                actual_type = _device_text(device_info.hardware_type)
                actual_channels = int(device_info.can_num)
                if actual_channels and actual_channels != channel_count:
                    raise can.CanInitializationError(
                        f"硬件型号不匹配：选择{model}，实际检测为{actual_type or '未知'}，"
                        f"有{actual_channels}路CAN"
                    )

            # 手册要求经典CAN在ZCAN_InitCAN之前通过“通道/baud_rate”设置波特率。
            path = f"{self._can_index}/baud_rate".encode("ascii")
            value = str(bitrate).encode("ascii")
            value_buffer = ctypes.create_string_buffer(value)
            if self._library.ZCAN_SetValue(
                self._device_handle, path, ctypes.cast(value_buffer, ctypes.c_void_p)
            ) != STATUS_OK:
                raise can.CanInitializationError(
                    f"设置ZLG {model} CAN{self._can_index + 1}波特率失败"
                )

            config = ZcanChannelInitConfig()
            config.can_type = TYPE_CAN
            config.can.acc_code = 0
            config.can.acc_mask = 0xFFFFFFFF
            config.can.filter = 0
            config.can.mode = 0
            self._channel_handle = self._library.ZCAN_InitCAN(
                self._device_handle, self._can_index, ctypes.byref(config)
            )
            if not self._channel_handle:
                raise can.CanInitializationError(
                    f"初始化ZLG {model} CAN{self._can_index + 1}失败"
                )
            if self._library.ZCAN_StartCAN(self._channel_handle) != STATUS_OK:
                raise can.CanInitializationError(
                    f"启动ZLG {model} CAN{self._can_index + 1}失败"
                )
        except Exception:
            self._close_native_handles()
            super().shutdown()
            raise

        self.channel_info = (
            f"ZLG {model}，设备{device_index}，CAN{self._can_index + 1}，"
            f"{bitrate // 1000} kbps"
        )

    def _close_native_handles(self) -> None:
        """按通道、设备顺序释放 ZCAN 原生句柄。"""
        channel_handle = self._channel_handle
        device_handle = self._device_handle
        self._channel_handle = None
        self._device_handle = None
        if channel_handle:
            try:
                self._library.ZCAN_ResetCAN(channel_handle)
            except (AttributeError, OSError):
                pass
        if device_handle:
            try:
                self._library.ZCAN_CloseDevice(device_handle)
            except (AttributeError, OSError):
                pass

    def _channel_error_code(self) -> int | None:
        """读取 ZCAN 通道当前错误码。"""
        if not self._channel_handle:
            return None
        info = ZcanChannelErrorInfo()
        if self._library.ZCAN_ReadChannelErrInfo(
            self._channel_handle, ctypes.byref(info)
        ) == STATUS_OK:
            return int(info.error_code)
        return None

    @staticmethod
    def _format_channel_error(error_code: int | None) -> str:
        """将 ZCAN 错误码转换为便于排查的中文信息。"""
        if error_code is None:
            return ""
        descriptions: list[str] = []
        if error_code & 0x0010:
            descriptions.append("CAN总线错误（无ACK、接线或波特率异常）")
        if error_code & 0x0020:
            descriptions.append("CAN控制器Bus-Off")
        text = "、".join(descriptions)
        suffix = f"，错误码=0x{error_code:08X}"
        return (f"，{text}" if text else "") + suffix

    def send(self, msg: can.Message, timeout: float | None = None) -> None:
        """发送一帧 CAN 报文并返回发送结果。"""
        if self._is_shutdown or not self._channel_handle:
            raise can.CanOperationError("ZLG CAN设备已经关闭")
        if msg.dlc > 8:
            raise can.CanOperationError("经典CAN帧最多只能携带8字节")

        transmit = ZcanTransmitData()
        can_id = int(msg.arbitration_id) & CAN_ID_MASK
        if msg.is_extended_id:
            can_id |= CAN_EFF_FLAG
        if msg.is_remote_frame:
            can_id |= CAN_RTR_FLAG
        if msg.is_error_frame:
            can_id |= CAN_ERR_FLAG
        transmit.frame.can_id = can_id
        transmit.frame.can_dlc = msg.dlc
        transmit.transmit_type = 0
        for index, value in enumerate(msg.data[:msg.dlc]):
            transmit.frame.data[index] = value

        # ZCAN_Transmit返回0可能只是设备刚启动或发送队列瞬时繁忙。按照调用方
        # 提供的超时短暂重试，避免状态轮询刚释放句柄后首帧被误判为永久失败。
        retry_seconds = 0.5 if timeout is None else max(0.0, float(timeout))
        deadline = time.monotonic() + retry_seconds
        error_code: int | None = None
        while True:
            with self._lock:
                result = self._library.ZCAN_Transmit(
                    self._channel_handle, ctypes.byref(transmit), 1
                )
            if result == 1:
                return
            error_code = self._channel_error_code()
            if time.monotonic() >= deadline:
                break
            if error_code is not None and error_code & 0x0020:
                # 手册说明ResetCAN后可再次StartCAN，用于恢复Bus-Off通道。
                with self._lock:
                    self._library.ZCAN_ResetCAN(self._channel_handle)
                    self._library.ZCAN_StartCAN(self._channel_handle)
            time.sleep(0.005)
        detail = self._format_channel_error(error_code)
        raise can.CanOperationError(
            f"ZLG {self._model} CAN{self._can_index + 1}发送失败{detail}"
        )

    def _recv_internal(self, timeout: float | None):
        """调用驱动接口读取并转换底层 CAN 帧。"""
        if self._is_shutdown or not self._channel_handle:
            raise can.CanOperationError("ZLG CAN设备已经关闭")
        wait_ms = 1000 if timeout is None else max(
            0, min(int(timeout * 1000), 0x7FFFFFFF)
        )
        received = ZcanReceiveData()
        with self._lock:
            result = self._library.ZCAN_Receive(
                self._channel_handle, ctypes.byref(received), 1, wait_ms
            )
        if result == 0:
            return None, False
        if result != 1:
            raise can.CanOperationError(
                f"ZLG {self._model} CAN{self._can_index + 1}接收失败"
            )

        raw_id = int(received.frame.can_id)
        dlc = min(int(received.frame.can_dlc), 8)
        message = can.Message(
            timestamp=time.time(),
            arbitration_id=raw_id & CAN_ID_MASK,
            is_extended_id=bool(raw_id & CAN_EFF_FLAG),
            is_remote_frame=bool(raw_id & CAN_RTR_FLAG),
            is_error_frame=bool(raw_id & CAN_ERR_FLAG),
            is_rx=True,
            channel=self._can_index,
            dlc=dlc,
            data=bytes(received.frame.data[:dlc]),
            check=True,
        )
        return message, False

    def shutdown(self) -> None:
        """停止底层 CAN 通道并安全释放设备句柄。"""
        if self._is_shutdown:
            return
        try:
            with self._lock:
                self._close_native_handles()
        finally:
            super().shutdown()
