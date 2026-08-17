"""Outbox 单轮同步器；线程调度由 GUI 生命周期负责。"""

from dataclasses import dataclass

from .outbox import CloudOutbox


@dataclass(frozen=True)
class SyncResult:
    """定义 SyncResult 接口响应数据模型。"""
    synced: int
    failed: int


class OutboxSyncWorker:
    """封装 OutboxSyncWorker 相关状态与操作。"""
    def __init__(self, outbox: CloudOutbox, uploaders: dict[str, object]):
        """初始化 OutboxSyncWorker，保存依赖并建立默认状态。"""
        self.outbox = outbox
        self.uploaders = uploaders

    def sync_once(self) -> SyncResult:
        """批量上传本地待同步记录并更新队列状态。"""
        synced = failed = 0
        for event in self.outbox.pending():
            uploader = self.uploaders.get(event["event_type"])
            if uploader is None:
                self.outbox.mark_failed(event["event_id"], "未知事件类型")
                failed += 1
                continue
            try:
                uploader(event["payload"])
                self.outbox.mark_synced(event["event_id"])
                synced += 1
            except Exception as exc:
                self.outbox.mark_failed(event["event_id"], str(exc))
                failed += 1
        return SyncResult(synced=synced, failed=failed)
