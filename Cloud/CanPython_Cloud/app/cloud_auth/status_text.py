"""把服务器协议状态转换为上位机使用的中文文案。"""

from __future__ import annotations


_STATUS_TEXT = {
    "PENDING_REVIEW": "等待审核",
    "APPROVED": "审核通过",
    "REJECTED": "审核拒绝",
    "CLAIMED": "许可证已领取",
    "COMPLETED": "已完成",
}


def review_status_text(status: object) -> str:
    """未知状态保留原值，便于未来扩展协议时定位兼容问题。"""
    value = str(status or "")
    return _STATUS_TEXT.get(value, value)
