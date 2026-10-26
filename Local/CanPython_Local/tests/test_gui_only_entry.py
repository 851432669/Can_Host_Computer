"""正式入口回归：旧设备命令必须在 GUI/CAN 初始化之前被拒绝。"""

from __future__ import annotations

import contextlib
import io
import runpy
import sys
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
IS_CLOUD = ROOT.name == "CanPython_Cloud"


class GuiOnlyEntryTests(unittest.TestCase):
    """使用假的 GUI 接口验证入口，不连接真实 CAN、不访问账号数据。"""

    def setUp(self):
        """独立加载入口，避免与其他测试的 app 模块发生相互污染。"""
        self.entry = runpy.run_path(str(ROOT / "main.py"), run_name="_entry_test")
        self.gui = ModuleType("app.gui_pyqt")
        self.gui.run_gui = Mock(return_value=0)
        self.config = ModuleType("app.cloud_auth.server_config")
        self.config.resolve_cloud_server_url = Mock(return_value="http://test.invalid")
        self.modules = {
            "app.gui_pyqt": self.gui,
            "app.cloud_auth.server_config": self.config,
        }

    def invoke(self, *arguments):
        """仅调用参数入口并捕获退出码；真实 Qt 和硬件均不会被初始化。"""
        with patch.dict(sys.modules, self.modules), \
                patch.object(sys, "argv", ["main.py", *arguments]), \
                contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                self.entry["main"]()
        return result.exception.code

    def test_device_commands_are_rejected_before_gui(self):
        """烧写、运行、复位、回滚不再存在命令行分发路径。"""
        for command in ("flash", "jump", "reset", "rollback"):
            with self.subTest(command=command):
                self.assertEqual(self.invoke(command), 2)
        self.gui.run_gui.assert_not_called()
        self.config.resolve_cloud_server_url.assert_not_called()

    def test_hardware_flags_and_firmware_arguments_are_rejected(self):
        """禁止通过残留适配器参数或固件位置参数绕过 GUI。"""
        for arguments in (
            ("flash", "firmware.hex"), ("--interface", "virtual"),
            ("--channel", "PCAN_USBBUS1"), ("--bitrate", "125000"),
            ("gui", "firmware.hex"),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.invoke(*arguments), 2)
        self.gui.run_gui.assert_not_called()

    def test_default_and_explicit_gui_still_launch(self):
        """双击 EXE 和旧的 gui 快捷方式仍进入登录界面。"""
        for arguments in ((), ("gui",)):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.invoke(*arguments), 0)
        self.assertEqual(self.gui.run_gui.call_count, 2)

    def test_help_has_no_device_actions(self):
        """帮助参数正常退出，不启动 GUI 或访问硬件。"""
        self.assertEqual(self.invoke("--help"), 0)
        self.gui.run_gui.assert_not_called()

    def test_selfcheck_marker_only_for_frozen_and_without_gui_or_server(self):
        """自检走原生校验且不进入账号/设备；源码不能冒充正式发行自检成功。"""
        for frozen in (False, True):
            output = io.StringIO()
            with patch.dict(sys.modules, self.modules), patch.object(
                    sys, "argv", ["main.py", "--check-security-components"]), patch.object(
                    sys, "frozen", frozen, create=True), patch(
                    "app.security.native_runtime.verify_native_runtime") as verify, \
                    contextlib.redirect_stdout(output):
                self.entry["main"]()
            verify.assert_called_once_with("cloud" if IS_CLOUD else "local")
            self.assertEqual("CAN_SECURITY_SELF_CHECK_V1:" in output.getvalue(), frozen)
        self.gui.run_gui.assert_not_called()
        self.config.resolve_cloud_server_url.assert_not_called()

    def test_entry_does_not_import_or_construct_host(self):
        """入口不依赖设备服务，内部业务服务仍留给登录后的工作线程。"""
        text = (ROOT / "main.py").read_text(encoding="utf-8-sig")
        self.assertNotIn("CanBootHost", text)
        self.assertNotIn("app.can_host", text)

    def test_server_selection_remains_gui_only(self):
        """Cloud 保留服务器选择；Local 不接受这些云端参数。"""
        if not IS_CLOUD:
            self.assertEqual(self.invoke("--local-server"), 2)
            self.gui.run_gui.assert_not_called()
            return
        self.assertEqual(self.invoke("gui", "--local-server"), 0)
        self.config.resolve_cloud_server_url.assert_called_with(None, local_test=True)
        self.gui.run_gui.assert_called_with("http://test.invalid", local_test=True)
        self.assertEqual(self.invoke("--server-url", "http://127.0.0.1:8080"), 0)
        self.config.resolve_cloud_server_url.assert_called_with(
            "http://127.0.0.1:8080", local_test=False)
        self.gui.run_gui.reset_mock()
        self.assertEqual(self.invoke("--local-server", "--server-url", "http://test"), 2)
        self.gui.run_gui.assert_not_called()


if __name__ == "__main__":
    unittest.main()
