"""诊断协议、模拟设备及四页GUI回归，所有硬件使用Virtual CAN。"""
import os
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton
from app.gui.popovers import PopoverMessageBox as QMessageBox
from app.gui.pages.diagnostics_page import DiagnosticsPage
from app.domain.diagnostics import rows_for, signed, INVALID
from app.services.bootloader import CanBootHost
from app.services.diagnostics import DeviceDiagnostics
from app.domain.protocol import BootloaderError
from app.gui.main_window import MainWindow


class DeviceDiagnosticTests(unittest.TestCase):
    def setUp(self):
        """每项测试隔离模拟设备和用户目录，不碰真实授权或烧录记录。"""
        self.directory = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {
            "CAN_UPGRADE_DATA_DIR": self.directory.name, "CAN_SIMULATION_FAST": "1"})
        self.environment.start()

    def tearDown(self):
        """释放测试目录，避免数据库句柄污染下一项。"""
        self.environment.stop()
        self.directory.cleanup()

    def host(self):
        """创建正常App状态的虚拟主机，协议仍走真实传输层。"""
        host = CanBootHost("virtual", "CAN1", 125000)
        host.bus.device.state["mode"] = "App"
        host.bus.device.state["transition"] = ""
        return host

    def test_all_modules_round_trip(self):
        """字段编号与真实协议一致，完整查询不触发下载或改变模式。"""
        host = self.host()
        try:
            result = DeviceDiagnostics(host).read()
            self.assertEqual(set(result["groups"]), {"ec200u", "gnss", "eeprom"})
            self.assertTrue(result["simulated"])
            self.assertEqual(result["values"][33], 65536)
            self.assertEqual(dict(rows_for("ec200u", result["values"]))["IMEI"], "860000000000001")
            self.assertEqual(dict(rows_for("gnss", result["values"]))["定位状态"], "定位有效")
            self.assertEqual(host.bus.device.state["mode"], "App")
        finally:
            host.close()

    def test_eeprom_test_requires_action_and_confirms_result(self):
        """显式测试前未执行，执行后从设备状态查询到真实模拟结果。"""
        host = self.host()
        try:
            service = DeviceDiagnostics(host)
            self.assertEqual(service.read("eeprom")["values"][36], 0)
            self.assertEqual(service.test_eeprom()["values"][36], 2)
            self.assertEqual(service.read("eeprom")["values"][32], 2)
        finally:
            host.close()

    def test_boot_mode_is_read_only_rejected(self):
        """Boot模式不启动App模块，也不隐式发升级或跳转命令。"""
        host = self.host()
        try:
            host.bus.device.state.update(mode="Boot", boot_deadline=time.time()+35)
            with self.assertRaisesRegex(BootloaderError, "先运行App"):
                DeviceDiagnostics(host).read()
            self.assertEqual(host.bus.device.state["mode"], "Boot")
        finally:
            host.close()

    def test_stale_gnss_hides_old_coordinates(self):
        """无近期报文时保留诊断统计，但坐标、速度和时间不伪装成当前数据。"""
        values = {16: 0, 17: 1, 18: 312304000, 19: 1214737000, 22: int(time.time())}
        result = dict(rows_for("gnss", values))
        self.assertEqual(result["纬度"], "--")
        self.assertEqual(result["北京时间"], "--")

    def test_time_is_beijing_and_negative_coordinates(self):
        """UTC只转换一次为北京时间，有符号坐标不发生溢出。"""
        values = {16: 1, 17: 1, 18: (-10000000)&INVALID, 19: 0, 22: 1767225600}
        result = dict(rows_for("gnss", values))
        self.assertEqual(result["纬度"], "-1.0000000°")
        self.assertEqual(result["北京时间"], "2026-01-01 08:00:00")
        self.assertEqual(signed(0xFFFFFFFF), -1)

    def test_page_only_exposes_refresh_all(self):
        """页面仅保留刷新全部，并保留独立写验；三模块更新时间一致。"""
        app = QApplication.instance() or QApplication([])
        calls = []
        page = DiagnosticsPage(calls.append)
        try:
            self.assertEqual([button.text() for button in page.findChildren(QPushButton)],
                             ["刷新全部", "保留区写入验证"])
            page.set_available(True)
            page.refresh_all.click()
            self.assertEqual(calls, ["all"])
            groups = ("ec200u", "gnss", "eeprom")
            page.show_snapshot({"groups": groups, "values": {}}, "2026-10-15 10:00:00")
            stamps = {page.fields[(group, "_stamp")].text() for group in groups}
            self.assertEqual(stamps, {"最后查询：2026-10-15 10:00:00"})
        finally:
            page.close()
            app.processEvents()

    def test_gui_diagnostics_and_interlock(self):
        """四页导航、查询回显、取消写验、烧录互斥和断开清空均由真实Qt流程验证。"""
        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        window._countdown_timer.stop()
        def settle():
            """交付线程信号并等待硬件句柄关闭，最长十秒。"""
            deadline = time.monotonic()+10
            while window._operation_running and time.monotonic() < deadline:
                QTest.qWait(20)
            QTest.qWait(100)
            window._poll_timer.stop()
            self.assertFalse(window._operation_running)
        try:
            window.interface.setCurrentText("Virtual CAN")
            window.connect_can()
            settle()
            window._show_page(2)
            self.assertEqual(window.page_stack.count(), 4)
            window.diagnostics_page.refresh_all.click()
            settle()
            self.assertIn("1.780", window.diagnostics_page.fields[("ec200u", "STATUS电压")].text())
            self.assertIn("模拟", window.diagnostics_page.hint.text())
            before = window.log.toPlainText()
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                window.request_diagnostics("test")
            self.assertFalse(window._operation_running)
            window._operation_running = True
            window._operation_name = "flash"
            window._diagnostics_availability()
            self.assertFalse(window.diagnostics_page.refresh_all.isEnabled())
            window._operation_running = False
            window._disconnect_can_state("测试断开")
            self.assertEqual(window.diagnostics_page.fields[("ec200u", "STATUS电压")].text(), "--")
            self.assertIn(before, window.log.toPlainText())
        finally:
            window._poll_timer.stop()
            window.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()

