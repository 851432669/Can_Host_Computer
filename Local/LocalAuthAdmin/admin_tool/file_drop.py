"""签发页本地文件拖入：只接受单个本地JSON/申请/授权文件，不自动联网或签发。"""
from pathlib import Path
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget


def dropped_file(mime):
    """悬停只做URI与扩展名检查，不读取文件或触碰管理员凭据。"""
    urls = mime.urls() if mime.hasUrls() else []
    if len(urls) != 1:
        raise ValueError("请一次拖入一个注册申请、延期申请或已有授权文件")
    url = urls[0]
    if not url.isLocalFile() or url.host().casefold() not in ("", "localhost"):
        raise ValueError("仅支持本地文件，不会从网址下载申请或授权")
    path = Path(url.toLocalFile())
    if path.suffix.casefold() not in (".json", ".canreq", ".canauth"):
        raise ValueError("请拖入CAN申请或授权文件（.canreq.json / .canauth.json）")
    return path


class FileDropArea(QWidget):
    """整个签发页可接收拖入，路径框/预览区不吞掉文件拖放事件。"""
    file_dropped = pyqtSignal(str)
    file_rejected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        try:
            dropped_file(event.mimeData())
            event.acceptProposedAction()
        except ValueError:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        try:
            path = dropped_file(event.mimeData())
            if not path.is_file():
                raise ValueError("拖入的不是可读取的申请/授权文件")
            event.acceptProposedAction()
            self.file_dropped.emit(str(path))
        except (ValueError, OSError) as exc:
            event.ignore()
            self.file_rejected.emit(str(exc))
