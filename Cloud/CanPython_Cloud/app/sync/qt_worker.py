"""Qt后台补传线程，网络请求不会阻塞CAN操作和界面按钮。"""

from PyQt6.QtCore import QThread

from ..cloud_auth.api_client import CloudAccountApi
from .outbox import CloudOutbox
from .worker import OutboxSyncWorker
from .trace_upload import upload_trace
from .summary_upload import upload_summary


class CloudSyncThread(QThread):
    """每次启动完成一轮补传；SQLite连接只在线程内部创建和关闭。"""

    def __init__(self, server_url: str, access_token: str, parent=None, *, scope=None):
        """初始化 CloudSyncThread，保存依赖并建立默认状态。"""
        super().__init__(parent)
        self.server_url = server_url
        self.access_token = access_token
        self.scope = scope

    def run(self) -> None:
        """执行当前任务并返回处理结果。"""
        if self.scope is None:
            return  # 无身份上下文绝不补传旧共享队列，防止串账号。
        outbox = CloudOutbox(scope=self.scope)
        api = CloudAccountApi(self.server_url)
        try:
            worker = OutboxSyncWorker(outbox, {
                "FLASH_RECORD": lambda payload: upload_summary(
                    self.scope, api, self.access_token, payload),
                "TRACE_DATA": lambda payload: upload_trace(
                    self.scope, api, self.access_token, payload),
            })
            worker.sync_once()
        finally:
            outbox.close()
