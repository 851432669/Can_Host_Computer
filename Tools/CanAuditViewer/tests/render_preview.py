"""使用临时合成审计数据渲染预览，不截取真实用户资料或连接CAN。"""
from pathlib import Path
import os
from unittest.mock import patch
from fixtures import AuditFixture
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from PyQt6.QtGui import QFontDatabase
from viewer.application import configure_application
from viewer.window import ViewerWindow
from viewer.detail_dialog import DetailDialog
from viewer.frames_dialog import FramesDialog


def main():
    """离屏渲染查看器、关联详情与报文页，供人工检查布局。"""
    app = QApplication.instance() or QApplication([])
    # offscreen平台不自动枚举Windows字体；预览显式加载系统字体，不将字体打进EXE。
    font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc"
    if font.is_file():
        QFontDatabase.addApplicationFont(str(font))
    configure_application(app)
    fixture = AuditFixture()
    fixture.setUp()
    folder = Path(__file__).resolve().parents[1] / "artifacts"
    folder.mkdir(exist_ok=True)
    with patch("viewer.window.discover_databases", return_value=[fixture.store.path]):
        window = ViewerWindow()
    try:
        window.open_path(fixture.store.path)
        window.show()
        QTest.qWait(120)
        window.grab().save(str(folder / "viewer_preview.png"))
        detail = DetailDialog(window.reader, "upgrade_records", window.panel.items[0], window)
        try:
            detail.show()
            QTest.qWait(120)
            detail.grab().save(str(folder / "detail_preview.png"))
            frames = FramesDialog(window.reader, fixture.task_id, detail)
            try:
                frames.show()
                QTest.qWait(120)
                frames.grab().save(str(folder / "frames_preview.png"))
            finally:
                frames.close()
        finally:
            detail.close()
    finally:
        window.close()
        app.processEvents()
        fixture.tearDown()
    print("Rendered synthetic previews:", folder)


if __name__ == "__main__":
    main()
