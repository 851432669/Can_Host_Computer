"""GUI 中可选择的 CAN 硬件、通道和波特率。"""

INTERFACES = {
    "PEAK PCAN": "pcan",
    "USBCAN-I": "zlg_usbcan_i",
    "USBCAN-II": "zlg_usbcan_ii",
    "USBCAN-E-U": "zlg_usbcan_e_u",
    "USBCAN-2E-U": "zlg_usbcan_2e_u",
    "USBCAN-4E-U": "zlg_usbcan_4e_u",
    "Virtual CAN": "virtual",
}

CHANNEL_OPTIONS = {
    "pcan": [f"PCAN_USBBUS{i}" for i in range(1, 17)],
    "zlg_usbcan_i": ["CAN1"],
    "zlg_usbcan_ii": ["CAN1", "CAN2"],
    "zlg_usbcan_e_u": ["CAN1"],
    "zlg_usbcan_2e_u": ["CAN1", "CAN2"],
    "zlg_usbcan_4e_u": [f"CAN{i}" for i in range(1, 5)],
    "virtual": ["CAN1"],
}

BITRATE_OPTIONS_KBPS = (100, 125, 250, 500, 800, 1000)
BOOT_AUTO_RECOVERY_SECONDS = 35


def gui_interface_names() -> list[str]:
    """普通连接页直接列出真实适配器及 Virtual CAN。"""
    return list(INTERFACES)


def bitrate_label(value_kbps: int) -> str:
    """把数值转换为界面显示文本，例如 ``125 kbps``。"""
    return f"{value_kbps} kbps"


def bitrate_value(label: str) -> int:
    """把界面文本转换为python-can和厂商SDK使用的bit/s。"""
    return int(label.split()[0]) * 1000
