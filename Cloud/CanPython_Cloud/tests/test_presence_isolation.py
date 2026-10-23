"""旧账号迟到的心跳不得影响新账号；用线程事件控制时序，不连接服务器。"""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from app.cloud_auth.presence import CloudPresenceMonitor
from app.cloud_auth.service import CloudAuthorizationLostError


class PresenceIsolationTests(unittest.TestCase):
    def test_previous_account_response_cannot_update_or_logout_new_account(self):
        """旧请求成功或报撤销都必须丢弃，旧线程不能继续成为新账号的第二个心跳。"""
        for revoked in (False, True):
            with self.subTest(revoked=revoked):
                entered, release, new_updated = threading.Event(), threading.Event(), threading.Event()
                old = SimpleNamespace(username="old", login_mode="ONLINE")
                new = SimpleNamespace(username="new", login_mode="ONLINE")
                updates, losses = [], []

                def heartbeat(session):
                    """旧请求保持在途，待新会话开始后再返回旧账号结果。"""
                    if session is old:
                        entered.set()
                        release.wait(3)
                        if revoked:
                            raise CloudAuthorizationLostError("旧账号已中止")
                    return session

                def updated(session):
                    """记录可见更新，只允许新会话进入回调。"""
                    updates.append(session.username)
                    if session is new:
                        new_updated.set()

                service = Mock()
                service.heartbeat.side_effect = heartbeat
                monitor = CloudPresenceMonitor(service, interval_seconds=0.01,
                    on_session_updated=updated, on_authorization_lost=losses.append)
                old_thread = None
                try:
                    monitor.start(old)
                    self.assertTrue(entered.wait(1))
                    old_thread = monitor._thread
                    monitor.start(new)
                    self.assertTrue(new_updated.wait(1))
                    release.set()
                    old_thread.join(1)
                    self.assertFalse(old_thread.is_alive())
                    self.assertEqual(losses, [])
                    self.assertNotIn("old", updates)
                finally:
                    release.set()
                    monitor.stop(notify_server=False)
                    if old_thread is not None:
                        old_thread.join(1)


if __name__ == "__main__":
    unittest.main()
