"""离屏界面验收：生成带合成数据的截图，不打开真实账户日志或连接硬件/服务器。"""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication, QTableWidgetItem
from app.gui.main_window import MainWindow


def render():
    """使用真实主窗口、临时数据目录与假展示值，检查两版共用外观及更新记录布局。"""
    app = QApplication.instance() or QApplication([])
    font_file = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc"
    if font_file.is_file():
        QFontDatabase.addApplicationFont(str(font_file))
    app.setFont(QFont("Microsoft YaHei", 10))
    output = Path(__file__).resolve().parents[1] / "build/workspace_preview"
    output.mkdir(parents=True, exist_ok=True)
    previous = os.environ.get("CAN_UPGRADE_DATA_DIR")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["CAN_UPGRADE_DATA_DIR"] = folder
        window = MainWindow()
        try:
            window._poll_timer.stop()
            window._countdown_timer.stop()
            window.resize(1280, 800)
            # 仅修改展示控件，不伪造业务连接，不向真实审计库写入记录。
            card = window.connection_page.device_card
            card.connection_status.setText("CAN已连接 · 界面示例")
            card.mode_status.setText("App 模式，当前运行 App（可回退），版本 1_0_6")
            card.show_device_info({"uid": "DEMO00112233445566778899", "flash_kb": 128,
                                   "mcu_model": "STM32F103CBT6", "protocol_version": 2})
            table = window.connection_page.history
            table.setRowCount(1)
            for column, value in enumerate(("2026-10-21 10:58:59", "STM32F103CBT6",
                    "DEMO00112233445566778899", "PEAK PCAN", "CAN_App_Primary_Blink.hex",
                    "成功", "47.362")):
                table.setItem(0, column, QTableWidgetItem(value))
            window.connection_page.usage_history.record_count.setText("共1条，每页20条 · 示例")
            window.show()
            app.processEvents()
            window.grab().save(str(output / "workspace.png"))
            window.resize(1040, 700)
            app.processEvents()
            window.grab().save(str(output / "workspace_compact.png"))
            window.resize(1280, 800)
            window._shell.open_release_notes()
            app.processEvents()
            window._shell._release_dialog.grab().save(str(output / "release_notes.png"))
            window._shell._release_dialog.close()
            window._show_page(1)
            app.processEvents()
            window.grab().save(str(output / "flash.png"))
            window._show_page(3)
            app.processEvents()
            window.grab().save(str(output / "user.png"))
        finally:
            window.close()
            app.processEvents()
            if previous is None:
                os.environ.pop("CAN_UPGRADE_DATA_DIR", None)
            else:
                os.environ["CAN_UPGRADE_DATA_DIR"] = previous
    print(output)


if __name__ == "__main__":
    render()
