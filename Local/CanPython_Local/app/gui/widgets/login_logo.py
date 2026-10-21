"""登录高清标识：只从原始 420 PNG 缩放，跨 DPI 屏幕时重新渲染，绝不放大 ICO 小帧。"""
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QLabel
from ..resources import icon_path

LOGO_EXTENT = 74


class LoginLogo(QLabel):
    """两版登录页共用标识控件；源文件不写入、不压缩、不被二次缩放结果替代。"""

    def __init__(self, parent=None):
        """加载高清源图并建立逻辑尺寸；窗口图标继续由外壳单独使用多尺寸 ICO。"""
        super().__init__(parent)
        self._source = QPixmap(str(icon_path("logo_420x420.png")))
        self.setObjectName("loginLogo")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(98)
        self._refresh_pixmap()

    def scaled_for_ratio(self, ratio: float) -> QPixmap:
        """按设备像素比从原图生成物理像素，供实际显示及高 DPI 回归测试复用。"""
        if self._source.isNull():
            return QPixmap()
        ratio = max(1.0, float(ratio))
        side = round(LOGO_EXTENT * ratio)
        result = self._source.scaled(
            side, side, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        result.setDevicePixelRatio(ratio)
        return result

    def _refresh_pixmap(self) -> None:
        """从屏幕真实像素比更新图像；始终保留原始源图，不放大小尺寸缓存。"""
        self._display_pixmap = self.scaled_for_ratio(self.devicePixelRatioF())
        self.setPixmap(self._display_pixmap)

    def showEvent(self, event) -> None:
        """初次显示或从子表单返回时刷新，避免首次构造时尚未归属最终屏幕。"""
        super().showEvent(event)
        self._refresh_pixmap()

    def event(self, event):
        """跨缩放比例屏幕移动后响应 Qt 的 DPI 事件，不改变登录业务状态。"""
        result = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, "_source"):
            self._refresh_pixmap()
        return result
