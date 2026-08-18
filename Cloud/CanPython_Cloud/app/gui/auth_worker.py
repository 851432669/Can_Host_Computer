"""登录认证后台任务，避免网络超时阻塞 PyQt 主界面。"""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot


class OnlineLoginWorker(QObject):
    """在独立线程调用云端登录接口，并把结果安全送回界面线程。"""

    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, service, username: str, password: str) -> None:
        super().__init__()
        self.service = service
        self.username = username
        self.password = password

    @pyqtSlot()
    def run(self) -> None:
        """执行阻塞的HTTP认证；异常只以用户可读文本返回。"""
        try:
            self.succeeded.emit(
                self.service.online_login(self.username, self.password)
            )
        except Exception as exc:
            self.failed.emit(str(exc))
