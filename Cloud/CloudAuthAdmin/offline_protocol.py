"""离线授权文件协议的最小公共定义。

签发工具只需要格式编号和稳定 JSON 编码，不应为了这三个定义导入整个上位机工程。
两端协议升级时必须同步修改格式编号并增加兼容性测试。
"""

from __future__ import annotations

import json


REQUEST_FORMAT = "STM32_CAN_AUTH_REQUEST_V1"
AUTHORIZATION_FORMAT = "STM32_CAN_AUTHORIZATION_V1"


def canonical_json(value: object) -> bytes:
    """固定字段顺序和分隔符，确保 Ed25519 签名输入跨电脑一致。"""
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")

