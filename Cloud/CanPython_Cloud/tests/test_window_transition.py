"""登录交接与原生句柄回归；使用临时窗口，不连接 CAN、账号库或服务器。"""
import ast
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow
from app.gui.native_window_style import NativeWindowStyle, _set_attribute
from app.gui.theme import style_native_title_bar
from app.gui.window_transition import show_ready_window


class RecordedWindow(QMainWindow):
    """记录真实 Qt 绘制/关闭顺序，避免仅凭固定延时判断主窗口准备完毕。"""

    def __init__(self, events, name):
        """两个窗口共享时间序列，供交接测试验证上下层事件顺序。"""
        super().__init__()
        self.events, self.name = events, name
        self.resize(320, 220)

    def paintEvent(self, event):  # noqa: N802
        """记录完整绘制返回的位置，不拦截默认绘制。"""
        super().paintEvent(event)
        self.events.append(self.name + ":painted")

    def closeEvent(self, event):  # noqa: N802
        """保留默认关闭行为，仅记录关闭时点。"""
        self.events.append(self.name + ":closed")
        super().closeEvent(event)


class WindowTransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """可离屏执行；也允许显式使用 Windows 平台验证自然句柄创建。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        """窗口及事件均为测试专用，不读取真实用户界面记忆。"""
        self.events = []
        self.login = RecordedWindow(self.events, "login")
        self.main = RecordedWindow(self.events, "main")
        self.login.show()
        QTest.qWait(20)
        self.events.clear()

    def tearDown(self):
        """释放测试窗口和局部监听器，不留下计时器。"""
        self.main.close()
        self.login.close()
        self.main.deleteLater()
        self.login.deleteLater()
        QTest.qWait(5)

    def test_close_login_only_after_paint(self):
        """新窗口完整绘制后才关闭登录页、释放引用，且重复绘制不会重复回调。"""
        show_ready_window(self.main, self.login,
                          lambda: self.events.append("ready"))
        self.assertTrue(self.login.isVisible())
        QTest.qWait(50)
        self.assertTrue(self.main.isVisible())
        self.assertFalse(self.login.isVisible())
        self.assertLess(self.events.index("main:painted"),
                        self.events.index("login:closed"))
        self.assertLess(self.events.index("login:closed"), self.events.index("ready"))
        self.main.update()
        QTest.qWait(20)
        self.assertEqual(self.events.count("ready"), 1)
        self.assertEqual(self.events.count("login:closed"), 1)

    def test_early_close_keeps_login(self):
        """主窗口未绘制就关闭时，取消延迟交接，不造成两个窗口都消失。"""
        ready = Mock()
        show_ready_window(self.main, self.login, ready)
        self.main.close()
        QTest.qWait(30)
        self.assertTrue(self.login.isVisible())
        ready.assert_not_called()

    def test_no_previous_window(self):
        """独立启动目标窗口不要求存在登录页，首帧回调仍只执行一次。"""
        ready = Mock()
        show_ready_window(self.main, on_ready=ready)
        QTest.qWait(30)
        ready.assert_called_once_with()

    def test_style_does_not_create_hidden_native_window(self):
        """主题初始化不得提前创建 HWND；重复应用主题只安装一个监听器。"""
        self.assertFalse(self.main.testAttribute(Qt.WidgetAttribute.WA_WState_Created))
        style_native_title_bar(self.main)
        listener = self.main._native_window_style
        style_native_title_bar(self.main)
        self.assertIs(listener, self.main._native_window_style)
        self.assertFalse(self.main.testAttribute(Qt.WidgetAttribute.WA_WState_Created))

    def test_animation_restored_after_first_frame(self):
        """自然建窗暂关初始过渡，首帧后恢复；不长期禁用系统窗口动画。"""
        with patch("app.gui.native_window_style._set_attribute") as apply:
            listener = NativeWindowStyle(self.main)
            listener.eventFilter(self.main, QEvent(QEvent.Type.WinIdChange))
            self.assertTrue(any(call.args == (self.main, 3, 1)
                                for call in apply.call_args_list))
            self.assertFalse(any(call.args == (self.main, 3, 0)
                                 for call in apply.call_args_list))
            show_ready_window(self.main, self.login)
            QTest.qWait(40)
            self.assertEqual(apply.call_args.args, (self.main, 3, 0))

    def test_missing_handle_does_not_call_winid(self):
        """句柄尚不存在时直接返回，不借助 winId 触发隐式建窗。"""
        window = Mock()
        window.effectiveWinId.return_value = None
        with patch("app.gui.native_window_style.sys.platform", "win32"), \
                patch("app.gui.native_window_style.QApplication") as application:
            application.instance.return_value.platformName.return_value = "windows"
            _set_attribute(window, 35, 0)
        window.winId.assert_not_called()

    def test_entry_uses_first_frame_handoff(self):
        """真实入口的认证回调必须走交接层，不能又变成 show 后立即关闭登录页。"""
        source = Path(__file__).resolve().parents[1] / "app/gui/main_window.py"
        tree = ast.parse(source.read_text(encoding="utf-8-sig"))
        entry = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name == "run_gui")
        authenticated = next(n for n in entry.body if isinstance(n, ast.FunctionDef)
                             and n.name == "authenticated")
        calls = [n.func for n in ast.walk(authenticated) if isinstance(n, ast.Call)]
        self.assertTrue(any(isinstance(n, ast.Name) and n.id == "show_ready_window"
                            for n in calls))
        self.assertFalse(any(isinstance(n, ast.Attribute) and n.attr == "close"
                             for n in calls))


if __name__ == "__main__":
    unittest.main()
