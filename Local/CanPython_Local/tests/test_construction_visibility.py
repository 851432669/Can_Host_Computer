"""按真实角色检查页面与主窗口构造期；不认证真实用户、不连接CAN。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow
from app.auth.permissions import permissions_for_role
from app.gui.pages.flash_page import FlashPage
from app.gui.main_window import MainWindow
from app.gui.window_transition import show_ready_window


class TopLevelShows(QObject):
    """应用级监听同时覆盖短暂出现又被重新归入布局的控件。"""

    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.Show and obj.isWidgetType() and obj.isWindow():
            self.seen.append((type(obj).__name__, obj.text() if hasattr(obj, "text") else ""))
        return False


class ConstructionVisibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.probe = TopLevelShows()
        self.app.installEventFilter(self.probe)
        self.windows = []
        self.data = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {"CAN_UPGRADE_DATA_DIR": self.data.name})
        self.environment.start()

    def tearDown(self):
        self.app.removeEventFilter(self.probe)
        for window in self.windows:
            window.close()
            window.deleteLater()
        QTest.qWait(10)
        self.environment.stop()
        self.data.cleanup()

    def session(self, role):
        return SimpleNamespace(username="ui-"+role, display_name="界面测试", role=role,
                               account_id="ui-"+role, machine_id="test-machine",
                               authorization_end_utc="2030-01-01T00:00:00Z", access_token=None,
                               login_mode="OFFLINE", server_url="")

    def test_flash_page_constructor_has_no_top_level_shows_for_any_role(self):
        for role in ("USER", "ADMIN", "UNKNOWN"):
            with self.subTest(role=role):
                self.probe.seen.clear()
                page = FlashPage(Mock(), Mock(), permissions_for_role(role))
                self.windows.append(page)
                self.assertEqual(self.probe.seen, [])
                self.assertFalse(page.rollback_button.isWindow())
                self.assertIs(page.rollback_button.window(), page)
                self.assertEqual(page.rollback_button.isHidden(), role != "ADMIN")

    def test_shown_flash_page_retains_role_visibility_and_action_routing(self):
        for role in ("USER", "ADMIN"):
            with self.subTest(role=role):
                action = Mock()
                page = FlashPage(Mock(), action, permissions_for_role(role))
                self.windows.append(page)
                page.show()
                QTest.qWait(15)
                self.assertEqual(page.rollback_button.isVisible(), role == "ADMIN")
                if role == "ADMIN":
                    page.rollback_button.click()
                    action.assert_called_once_with("rollback")
                else:
                    action.assert_not_called()
                page.close()

    def test_real_main_constructor_has_no_top_level_shows_for_both_roles(self):
        for role in ("USER", "ADMIN"):
            with self.subTest(role=role):
                self.probe.seen.clear()
                window = MainWindow(self.session(role))
                self.windows.append(window)
                self.assertEqual(self.probe.seen, [])
                self.assertFalse(window.isVisible())
                window.close()

    def test_admin_handoff_shows_only_the_target_window(self):
        login = QMainWindow()
        self.windows.append(login)
        login.show()
        self.probe.seen.clear()
        window = MainWindow(self.session("ADMIN"))
        self.windows.append(window)
        show_ready_window(window, login)
        QTest.qWait(100)
        self.assertEqual(self.probe.seen, [("MainWindow", "")])
        self.assertFalse(login.isVisible())
