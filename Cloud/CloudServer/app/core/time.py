"""统一时间规则：数据库保存 UTC，接口同时提供北京时间。"""

from datetime import datetime, timedelta, timezone


UTC = timezone.utc
BEIJING = timezone(timedelta(hours=8))


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """MySQL DATETIME 读取后可能不带 tzinfo，在比较前恢复 UTC 语义。"""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def to_beijing(value: datetime) -> datetime:
    """将数据库时间规范化为带 +08:00 时区的北京时间。"""
    return ensure_utc(value).astimezone(BEIJING)
