"""登录界面离屏预览，支持通过 QT_SCALE_FACTOR=2 检查高清屏；不使用真实账户。"""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication
from tests.test_compact_login import create_window


def render():
    """在临时授权/许可证目录中渲染各页，不调用注册、登录或许可证导入。"""
    app = QApplication.instance() or QApplication([])
    font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc"
    if font.is_file():
        QFontDatabase.addApplicationFont(str(font))
    app.setFont(QFont("Microsoft YaHei", 10))
    output = Path(__file__).resolve().parents[1] / "build/login_preview"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        service, window = create_window(Path(folder))
        try:
            window.show()
            app.processEvents()
            suffix = "_2x" if window.devicePixelRatioF() >= 2 else ""
            for index, name in enumerate(("login", "register", "password_reset", "extend")):
                if index >= window.pages.count():
                    break
                window.pages.setCurrentIndex(index)
                window.centralWidget().set_animation_time(6.0)
                app.processEvents()
                window.grab().save(str(output / (name + suffix + ".png")))
                if index == 0:
                    window.remember_password.setChecked(True)
                    app.processEvents()
                    window.grab().save(str(output / ("login_checked" + suffix + ".png")))
                    window.remember_password.setChecked(False)
        finally:
            window.close()
            service.close()
            app.processEvents()
    print(output)


if __name__ == "__main__":
    render()
