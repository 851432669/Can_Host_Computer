"""云授权界面统一使用北京时间文本，存储仍保持UTC。"""

from datetime import datetime, timedelta, timezone

BEIJING = timezone(timedelta(hours=8))


def beijing_text(value: str | None) -> str:
    """将时间统一格式化为北京时间文本。"""
    if not value:
        return "未知"
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(BEIJING).strftime("%Y-%m-%d %H:%M:%S")
