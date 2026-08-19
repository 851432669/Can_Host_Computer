"""STM32 CAN Bootloader 协议定义。

本模块只保存协议数据，不依赖 python-can、Qt 或服务器，便于固件协议测试。
"""

from pathlib import Path

APP_A_ADDRESS = 0x08008000
APP_B_ADDRESS = 0x08013000
APP_ADDRESSES = (APP_A_ADDRESS, APP_B_ADDRESS)
APP_PRIMARY_ADDRESS = APP_A_ADDRESS
APP_SECONDARY_ADDRESS = APP_B_ADDRESS
APP_MAX_SIZE = 0xB000
DOWNLOAD_CHUNK_SIZE = 0x400
APP_VERSION_DESCRIPTOR_MAGIC = 0x31565041
APP_VERSION_DESCRIPTOR_TRAILER = 0xC35AA53C

CAN_ID_COMMAND = 0x600
CAN_ID_DATA = 0x601
CAN_ID_RESPONSE = 0x580
CAN_ID_APP_COMMAND = 0x602
CAN_ID_APP_RESPONSE = 0x581

CMD_JUMP_APP = 0x01
CMD_ENTER_UPDATE = 0x02
CMD_RESET_BOOT = 0x03
CMD_START = 0x10
CMD_DATA = 0x11
CMD_FINISH = 0x12
CMD_ABORT = 0x13
CMD_INFO = 0x04
CMD_DEVICE_INFO = 0x05
CMD_PROGRESS = 0x14
CMD_SEC_NONCE = 0x15
CMD_AUTH_TAG = 0x16
CMD_ROLLBACK = 0x17

IMAGE_STATE_TEXT = {
    1: "旧版App A迁移模式",
    2: "旧版App B迁移模式",
    3: "正式版本（无回退镜像）",
    4: "正式版本（可回退）",
    5: "待交换",
    6: "正在交换",
    7: "新版本试运行，等待确认",
    8: "正在回滚",
    9: "迁移版本试运行，等待确认",
}
INFO_SWAP_STATE_FLAG = 0x0100

STATUS_TEXT = {
    0x00: "成功", 0x01: "未知命令", 0x02: "当前状态不允许",
    0x03: "固件或数据长度错误", 0x04: "Flash 擦写失败",
    0x05: "数据帧序号错误", 0x06: "CRC32 校验失败",
    0x07: "目标App未通过完整升级校验或向量表无效", 0x08: "HMAC-SHA256 认证失败",
    0x09: "安全升级参数错误",
}

DEFAULT_KEY_PATH = Path(__file__).resolve().parents[2] / "firmware_key.hex"

INTERFACES = {
    "PEAK PCAN": "pcan",
    "ZLG USBCAN-I": "zlg_usbcan_i",
    "ZLG USBCAN-II": "zlg_usbcan_ii",
    "ZLG USBCAN-E-U": "zlg_usbcan_e_u",
    "ZLG USBCAN-2E-U": "zlg_usbcan_2e_u",
    "ZLG USBCAN-4E-U": "zlg_usbcan_4e_u",
}

DEFAULT_CHANNELS = {
    "pcan": "PCAN_USBBUS1",
    "zlg_usbcan_i": "CAN1",
    "zlg_usbcan_ii": "CAN1",
    "zlg_usbcan_e_u": "CAN1",
    "zlg_usbcan_2e_u": "CAN1",
    "zlg_usbcan_4e_u": "CAN1",
}


class BootloaderError(RuntimeError):
    """Bootloader 返回错误或 CAN 通信失败。"""


class ServerApiError(RuntimeError):
    """升级服务器不可用或返回数据格式错误。"""
