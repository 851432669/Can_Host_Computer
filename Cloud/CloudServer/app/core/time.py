"""统一时间规则：数据库保存 UTC，接口同时提供北京时间。"""

from datetime import datetime, timedelta, timezone


UTC = timezone.utc
BEIJING = timezone(timedelta(hours=8))


def utc_now() -> datetime:
    """返回带 UTC 时区信息的当前时间。"""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """MySQL DATETIME 读取后可能不带 tzinfo，在比较前恢复 UTC 语义。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def to_beijing(value: datetime) -> datetime:
    """将数据库时间规范化为带 +08:00 时区的北京时间。"""
    return ensure_utc(value).astimezone(BEIJING)
