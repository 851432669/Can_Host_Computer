"""Qt后台补传线程，网络请求不会阻塞CAN操作和界面按钮。"""

from PyQt6.QtCore import QThread

from ..cloud_auth.api_client import CloudAccountApi
from .outbox import CloudOutbox
from .worker import OutboxSyncWorker


class CloudSyncThread(QThread):
    """每次启动完成一轮补传；SQLite连接只在线程内部创建和关闭。"""

    def __init__(self, server_url: str, access_token: str, parent=None):
        """初始化 CloudSyncThread，保存依赖并建立默认状态。"""
        super().__init__(parent)
        self.server_url = server_url
        self.access_token = access_token

    def run(self) -> None:
        """执行当前任务并返回处理结果。"""
        outbox = CloudOutbox()
        api = CloudAccountApi(self.server_url)
        try:
            worker = OutboxSyncWorker(outbox, {
                "FLASH_RECORD": lambda payload: api.upload_flash_record(
                    payload, self.access_token
                )
            })
            worker.sync_once()
        finally:
            outbox.close()
