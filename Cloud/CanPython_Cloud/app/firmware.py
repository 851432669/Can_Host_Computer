"""固件读取、BIN/HEX解析、加密和校验接口。"""

from .domain.protocol import DEFAULT_KEY_PATH
from .firmware_tools import (
    firmware_trace_metadata,
    load_firmware,
    load_firmware_key,
    make_secure_image,
)

__all__ = [
    "DEFAULT_KEY_PATH",
    "firmware_trace_metadata",
    "load_firmware",
    "load_firmware_key",
    "make_secure_image",
]
