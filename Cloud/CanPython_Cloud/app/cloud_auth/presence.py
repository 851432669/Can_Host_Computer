"""在线会话心跳协调器；不依赖GUI，便于测试和后续更换界面。"""

from __future__ import annotations

import threading
from collections.abc import Callable

from .models import CloudAuthSession
from .service import CloudAuthenticationService, CloudAuthorizationLostError


class CloudPresenceMonitor:
    """后台周期续报在线状态，并在主动退出时通知服务器。"""

    def __init__(
        self,
        service: CloudAuthenticationService,
        interval_seconds: int = 10,
        on_session_updated: Callable[[CloudAuthSession], None] | None = None,
        on_authorization_lost: Callable[[str], None] | None = None,
    ):
        """初始化 CloudPresenceMonitor，保存依赖并建立默认状态。"""
        self.service = service
        self.interval_seconds = interval_seconds
        self.on_session_updated = on_session_updated
        self.on_authorization_lost = on_authorization_lost
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._session: CloudAuthSession | None = None
        self._generation = 0

    def start(self, session: CloudAuthSession) -> None:
        """启动后台任务或周期性服务。"""
        self.stop(notify_server=False)
        self._session = session
        if session.login_mode != "ONLINE":
            return
        self._stop_event.clear()
        generation = self._generation
        self._thread = threading.Thread(
            target=lambda: self._loop(generation), name="cloud-presence", daemon=True
        )
        self._thread.start()

    def _loop(self, generation) -> None:
        # 登录成功已经创建了在线记录，首个心跳无需立刻占用一次请求。
        """循环执行在线心跳和授权状态同步。"""
        while generation == self._generation and not self._stop_event.wait(self.interval_seconds):
            session = self._session
            if session is None:
                return
            try:
                updated = self.service.heartbeat(session)
                # 旧账号的网络请求可能在注销后才返回，不能更新或退出后来登录的账号。
                if generation != self._generation or self._session is not session:
                    return
                if self.on_session_updated:
                    self.on_session_updated(updated)
            except CloudAuthorizationLostError as exc:
                if generation != self._generation or self._session is not session:
                    return
                if self.on_authorization_lost:
                    self.on_authorization_lost(str(exc))
                return
            except Exception:
                # 短暂断网不影响CAN烧录；服务器会在超时后自动显示OFFLINE。
                continue

    def stop(self, *, notify_server: bool) -> None:
        """停止后台任务并等待资源安全释放。"""
        session = self._session
        self._generation += 1
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.2)
        self._thread = None
        self._session = None
        if notify_server and session is not None:
            try:
                self.service.logout(session)
            except Exception:
                # 应用退出不应被网络异常阻塞；服务端仍会按心跳超时离线。
                pass
