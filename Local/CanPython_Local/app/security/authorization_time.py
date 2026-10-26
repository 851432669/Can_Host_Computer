"""授权时间边界：由签名校验、登录和操作复核调用，不信任无时区的本地时间。"""
from datetime import datetime, timezone


def parse_instant(value):
    """解析带时区的 ISO 时间并归一到 UTC；坏格式只抛中文 ValueError。"""
    try:
        if not isinstance(value, str) or not 1 <= len(value) <= 64 or "T" not in value:
            raise ValueError("format")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone")
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("授权时间无效或缺少时区，请联系管理员核对") from exc


def validate_window(start, end, *, now=None, check_time=True,
                    future_message="账号授权尚未生效",
                    expired_message="账号授权已经过期，请申请续期授权"):
    """统一采用 [开始, 结束)；结束瞬间已到期，不改变原签名或数据库内容。"""
    first, last = parse_instant(start), parse_instant(end)
    if last <= first:
        raise ValueError("授权起止时间无效，请联系管理员核对")
    if check_time:
        current = now if now is not None else datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("校验时间缺少时区")
        if current < first:
            raise ValueError(future_message)
        if current >= last:
            raise ValueError(expired_message)
    return first, last
