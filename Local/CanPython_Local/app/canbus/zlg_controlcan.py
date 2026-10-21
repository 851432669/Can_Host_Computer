"""ZLG周立功经典CAN适配器的ControlCAN.dll封装。

本模块只负责厂商SDK调用，并实现python-can的BusABC接口。GUI和Bootloader业务层
不直接依赖ctypes，因此以后替换为ZCAN SDK时只需调整本文件和硬件工厂。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import struct
import sys
import threading
import time
from pathlib import Path

import can


# ZLG ControlCAN设备类型编号，来自厂商ControlCAN接口定义。
ZLG_DEVICE_TYPES: dict[str, tuple[int, str, int]] = {
    "zlg_usbcan_i": (3, "USBCAN-I", 1),
    "zlg_usbcan_ii": (4, "USBCAN-II", 2),
    "zlg_usbcan_e_u": (20, "USBCAN-E-U", 1),
    "zlg_usbcan_2e_u": (21, "USBCAN-2E-U", 2),
    "zlg_usbcan_4e_u": (31, "USBCAN-4E-U", 4),
    "zlg_usbcan_8e_u": (34, "USBCAN-8E-U", 8),
}

# ControlCAN的SJA1000位时序表。键为bit/s，值为Timing0/Timing1。
ZLG_BIT_TIMINGS = {
    100_000: (0x04, 0x1C),
    125_000: (0x03, 0x1C),
    250_000: (0x01, 0x1C),
    500_000: (0x00, 0x1C),
    800_000: (0x00, 0x16),
    1_000_000: (0x00, 0x14),
}


class VciInitConfig(ctypes.Structure):
    """定义 VciInitConfig 对应的底层 C 数据结构映射。"""
    _fields_ = [
        ("AccCode", ctypes.c_uint32),
        ("AccMask", ctypes.c_uint32),
        ("Reserved", ctypes.c_uint32),
        ("Filter", ctypes.c_uint8),
        ("Timing0", ctypes.c_uint8),
        ("Timing1", ctypes.c_uint8),
        ("Mode", ctypes.c_uint8),
    ]


class VciCanObject(ctypes.Structure):
    """定义 VciCanObject 对应的底层 C 数据结构映射。"""
    _fields_ = [
        ("ID", ctypes.c_uint32),
        ("TimeStamp", ctypes.c_uint32),
        ("TimeFlag", ctypes.c_uint8),
        ("SendType", ctypes.c_uint8),
        ("RemoteFlag", ctypes.c_uint8),
        ("ExternFlag", ctypes.c_uint8),
        ("DataLen", ctypes.c_uint8),
        ("Data", ctypes.c_uint8 * 8),
        ("Reserved", ctypes.c_uint8 * 3),
    ]


def _candidate_dll_paths(interface: str) -> list[Path]:
    """返回源码、打包 EXE 和显式配置下的 ControlCAN 候选位置。"""
    del interface  # 当前SDK由一个ControlCAN.dll按设备类型分发到kerneldlls。
    paths: list[Path] = []
    override = os.environ.get("ZLG_CONTROL_CAN_DLL")
    if override:
        paths.append(Path(override))
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    driver_root = Path(__file__).resolve().parents[2] / "drivers" / "zlg"
    paths.append(bundle_root / "drivers" / "zlg" / "ControlCAN.dll")
    paths.append(Path(sys.executable).resolve().parent / "drivers" / "zlg" / "ControlCAN.dll")
    paths.append(driver_root / "ControlCAN.dll")
    paths.append(Path.cwd() / "ControlCAN.dll")
    return paths


def _pe_bitness(path: Path) -> int | None:
    """读取PE文件头并返回32/64位，避免让ctypes输出难以理解的位数错误。"""
    try:
        with path.open("rb") as stream:
            if stream.read(2) != b"MZ":
                return None
            stream.seek(0x3C)
            pe_offset = struct.unpack("<I", stream.read(4))[0]
            stream.seek(pe_offset)
            if stream.read(4) != b"PE\0\0":
                return None
            machine = struct.unpack("<H", stream.read(2))[0]
    except (OSError, struct.error):
        return None
    return {0x014C: 32, 0x8664: 64}.get(machine)


def _load_controlcan(interface: str):
    """定位并加载 ControlCAN 动态链接库。"""
    errors: list[str] = []
    checked_paths: set[Path] = set()
    process_bits = ctypes.sizeof(ctypes.c_void_p) * 8
    for path in _candidate_dll_paths(interface):
        path = path.resolve()
        if path in checked_paths:
            continue
        checked_paths.add(path)
        if not path.is_file():
            continue
        dll_bits = _pe_bitness(path)
        if dll_bits is not None and dll_bits != process_bits:
            errors.append(
                f"{path}: DLL为{dll_bits}位，但当前上位机为{process_bits}位"
            )
            continue
        try:
            return ctypes.WinDLL(str(path))
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    library_name = ctypes.util.find_library("ControlCAN")
    if library_name:
        try:
            return ctypes.WinDLL(library_name)
        except OSError as exc:
            errors.append(f"{library_name}: {exc}")
    detail = "；".join(errors)
    if detail:
        detail = "；加载详情：" + detail
    raise can.CanInitializationError(
        "未找到与当前上位机位数一致的ZLG ControlCAN.dll。请提供包含VCI接口且"
        "位数匹配的SDK；也可以设置环境变量ZLG_CONTROL_CAN_DLL指向兼容DLL"
        f"{detail}"
    )


def _configure_api(library) -> None:
    """声明动态库函数签名，保证 ctypes 参数正确转换。"""
    uint = ctypes.c_uint32
    library.VCI_OpenDevice.argtypes = (uint, uint, uint)
    library.VCI_OpenDevice.restype = uint
    library.VCI_CloseDevice.argtypes = (uint, uint)
    library.VCI_CloseDevice.restype = uint
    library.VCI_InitCAN.argtypes = (uint, uint, uint, ctypes.POINTER(VciInitConfig))
    library.VCI_InitCAN.restype = uint
    library.VCI_StartCAN.argtypes = (uint, uint, uint)
    library.VCI_StartCAN.restype = uint
    library.VCI_ResetCAN.argtypes = (uint, uint, uint)
    library.VCI_ResetCAN.restype = uint
    library.VCI_ClearBuffer.argtypes = (uint, uint, uint)
    library.VCI_ClearBuffer.restype = uint
    library.VCI_Transmit.argtypes = (
        uint, uint, uint, ctypes.POINTER(VciCanObject), uint,
    )
    library.VCI_Transmit.restype = uint
    library.VCI_Receive.argtypes = (
        uint, uint, uint, ctypes.POINTER(VciCanObject), uint, ctypes.c_int,
    )
    library.VCI_Receive.restype = uint


def parse_zlg_channel(channel: str, channel_count: int) -> int:
    """将GUI的CAN1..CAN8转换为SDK使用的0起始通道编号。"""
    text = str(channel).strip().upper()
    if text.startswith("CAN"):
        index = int(text[3:]) - 1
    else:
        index = int(text)
    if not 0 <= index < channel_count:
        raise can.CanInitializationError(
            f"ZLG通道{channel!r}超出范围，该型号支持CAN1..CAN{channel_count}"
        )
    return index


class ZlgControlCanBus(can.BusABC):
    """通过ControlCAN.dll访问ZLG经典CAN设备。"""

    def __init__(self, interface: str, channel: str, bitrate: int,
                 can_filters=None, device_index: int = 0, **kwargs) -> None:
        """初始化 ZlgControlCanBus，保存依赖并建立默认状态。"""
        del kwargs
        try:
            device_type, model, channel_count = ZLG_DEVICE_TYPES[interface]
        except KeyError as exc:
            raise can.CanInitializationError(f"不支持的ZLG型号：{interface}") from exc
        if bitrate not in ZLG_BIT_TIMINGS:
            raise can.CanInitializationError(
                f"ZLG ControlCAN暂不支持波特率{bitrate} bit/s"
            )
        self._device_type = device_type
        self._device_index = int(device_index)
        self._can_index = parse_zlg_channel(channel, channel_count)
        self._model = model
        self._lock = threading.Lock()
        self._device_open = False
        # 先初始化BusABC状态，确保随后DLL加载失败时对象也能安全释放。
        super().__init__(channel=channel, can_filters=can_filters)
        try:
            self._library = _load_controlcan(interface)
        except Exception:
            super().shutdown()
            raise
        _configure_api(self._library)

        if self._library.VCI_OpenDevice(device_type, self._device_index, 0) != 1:
            super().shutdown()
            raise can.CanInitializationError(
                f"打开ZLG {model}失败，请确认驱动、设备索引0和USB连接"
            )
        self._device_open = True
        timing0, timing1 = ZLG_BIT_TIMINGS[bitrate]
        config = VciInitConfig(
            AccCode=0, AccMask=0xFFFFFFFF, Reserved=0, Filter=1,
            Timing0=timing0, Timing1=timing1, Mode=0,
        )
        try:
            if self._library.VCI_InitCAN(
                    device_type, self._device_index, self._can_index,
                    ctypes.byref(config)) != 1:
                raise can.CanInitializationError(
                    f"初始化ZLG {model} CAN{self._can_index + 1}失败"
                )
            if self._library.VCI_StartCAN(
                    device_type, self._device_index, self._can_index) != 1:
                raise can.CanInitializationError(
                    f"启动ZLG {model} CAN{self._can_index + 1}失败"
                )
        except Exception:
            self._library.VCI_CloseDevice(device_type, self._device_index)
            self._device_open = False
            super().shutdown()
            raise

        self.channel_info = (
            f"ZLG {model}，设备0，CAN{self._can_index + 1}，{bitrate // 1000} kbps"
        )

    def send(self, msg: can.Message, timeout: float | None = None) -> None:
        """发送一帧 CAN 报文并返回发送结果。"""
        del timeout  # ControlCAN的VCI_Transmit接口没有独立超时参数。
        if self._is_shutdown:
            raise can.CanOperationError("ZLG CAN设备已经关闭")
        if msg.dlc > 8:
            raise can.CanOperationError("ControlCAN只支持最大8字节的经典CAN帧")
        frame = VciCanObject()
        frame.ID = msg.arbitration_id
        frame.SendType = 0
        frame.RemoteFlag = int(msg.is_remote_frame)
        frame.ExternFlag = int(msg.is_extended_id)
        frame.DataLen = msg.dlc
        for index, value in enumerate(msg.data[:msg.dlc]):
            frame.Data[index] = value
        with self._lock:
            result = self._library.VCI_Transmit(
                self._device_type, self._device_index, self._can_index,
                ctypes.byref(frame), 1,
            )
        if result != 1:
            raise can.CanOperationError(
                f"ZLG {self._model} CAN{self._can_index + 1}发送失败"
            )

    def _recv_internal(self, timeout: float | None):
        """调用驱动接口读取并转换底层 CAN 帧。"""
        if self._is_shutdown:
            raise can.CanOperationError("ZLG CAN设备已经关闭")
        wait_ms = 1000 if timeout is None else max(
            0, min(int(timeout * 1000), 0x7FFFFFFF)
        )
        frame = VciCanObject()
        with self._lock:
            result = self._library.VCI_Receive(
                self._device_type, self._device_index, self._can_index,
                ctypes.byref(frame), 1, wait_ms,
            )
        if result == 0:
            return None, False
        if result == 0xFFFFFFFF:
            raise can.CanOperationError(
                f"ZLG {self._model} CAN{self._can_index + 1}接收失败"
            )
        message = can.Message(
            timestamp=time.time(), arbitration_id=frame.ID,
            is_extended_id=bool(frame.ExternFlag),
            is_remote_frame=bool(frame.RemoteFlag), is_rx=True,
            channel=self._can_index, dlc=frame.DataLen,
            data=bytes(frame.Data[:frame.DataLen]), check=True,
        )
        return message, False

    def shutdown(self) -> None:
        """停止底层 CAN 通道并安全释放设备句柄。"""
        if self._is_shutdown:
            return
        try:
            if self._device_open:
                with self._lock:
                    self._library.VCI_ResetCAN(
                        self._device_type, self._device_index, self._can_index)
                    self._library.VCI_CloseDevice(
                        self._device_type, self._device_index)
                self._device_open = False
        finally:
            super().shutdown()
