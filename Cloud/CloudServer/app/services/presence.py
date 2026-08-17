"""登录会话在线状态判断，网页与API共用60秒超时口径。"""

from datetime import timedelta

from app.core.time import ensure_utc, utc_now

PRESENCE_TIMEOUT = timedelta(seconds=60)


def session_is_online(last_seen_at, revoked_at, now=None) -> bool:
    """判断指定登录会话是否仍处于在线状态。"""
    if revoked_at is not None or last_seen_at is None:
        return False
    current = now or utc_now()
    return current - ensure_utc(last_seen_at) <= PRESENCE_TIMEOUT
