"""版本动态与浅色外壳回归：仅使用临时设置，不连接设备或服务器。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QLabel, QStackedWidget, QVBoxLayout, QWidget
from app.release_notes import load_release_notes, parse_release_notes, release_notes_path
from app.software_version import SOFTWARE_VERSION
from app.gui.release_notes_dialog import ReleaseNotesDialog
from app.gui.window_shell import PAGE_TITLES, WindowShell
from app.gui.theme import WORKSPACE_STYLE
from app.gui.theme_icons import navigation_icon


class ReleaseNotesTests(unittest.TestCase):
    """解析逻辑与 GUI 组合分别验证，历史内容不能执行 HTML 或触发升级动作。"""

    @classmethod
    def setUpClass(cls):
        """离屏创建一次 Qt 应用，所有测试不显示真实桌面窗口。"""
        cls.application = QApplication.instance() or QApplication([])

    def test_numeric_sort_and_multiline(self):
        """版本号按整数而非字符串排序，延续行合并且忽略文档其他标题。"""
        notes = parse_release_notes(
            "# 履历\n## 1.2.0 — 2026-10-20\n- 第一项\n  补充\n"
            "## 1.10.0 — 2026-10-21\n- 第二项\n")
        self.assertEqual([item.version for item in notes], ["1.10.0", "1.2.0"])
        self.assertEqual(notes[1].changes, ("第一项 补充",))

    def test_bundled_path_and_missing_file(self):
        """EXE 只查打包资源，缺少更新日志时返回空状态，不导致主窗口启动失败。"""
        with tempfile.TemporaryDirectory() as folder, patch.object(
                sys, "frozen", True, create=True), patch.object(
                sys, "_MEIPASS", folder, create=True):
            self.assertEqual(release_notes_path(), Path(folder) / "release/CHANGELOG.md")
            self.assertEqual(load_release_notes(), ())

    def test_current_history_present_and_dialog_select(self):
        """正式当前版本必须能在统一履历中找到，切换条目显示相应说明。"""
        notes = load_release_notes()
        self.assertTrue(any(item.version == SOFTWARE_VERSION for item in notes))
        dialog = ReleaseNotesDialog()
        self.assertEqual(dialog.version_label.text(), f"v{SOFTWARE_VERSION}")
        self.assertGreater(dialog.release_list.count(), 1)
        dialog.release_list.setCurrentRow(dialog.release_list.count() - 1)
        self.assertEqual(dialog.version_label.text(), f"v{notes[-1].version}")
        self.assertIn(notes[-1].changes[0], dialog.changes.toPlainText())
        self.assertFalse(dialog.isModal())
        dialog.close()

    def test_empty_history(self):
        """发行资源异常时，版本窗口显示清晰空状态而不是系统错误弹窗。"""
        with patch("app.gui.release_notes_dialog.load_release_notes", return_value=()):
            dialog = ReleaseNotesDialog()
            self.assertEqual(dialog.version_label.text(), "暂无更新记录")
            dialog.close()

    def test_plain_text_changes(self):
        """日志中的 HTML 字符仅按字面显示，不能加载网页或执行链接。"""
        from app.release_notes import ReleaseNote
        sample = ReleaseNote(SOFTWARE_VERSION, "2026-10-21", ("<b>纯文本</b>",))
        with patch("app.gui.release_notes_dialog.load_release_notes", return_value=(sample,)):
            dialog = ReleaseNotesDialog()
            self.assertIn("<b>纯文本</b>", dialog.changes.toPlainText())
            self.assertFalse(dialog.changes.openExternalLinks())
            dialog.close()

    def test_navigation_and_unread_memory(self):
        """四页切换保留功能，顶栏常驻；读后记忆按 Local/Cloud 隔离。"""
        with tempfile.TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / "ui.ini"), QSettings.Format.IniFormat)

            def create(edition):
                """使用轻量假页面验证外壳，不初始化审计、授权或 CAN。"""
                pages = QStackedWidget()
                for title in PAGE_TITLES:
                    page = QWidget()
                    label = QLabel(title)
                    label.setObjectName("pageTitle")
                    QVBoxLayout(page).addWidget(label)
                    pages.addWidget(page)
                shell = WindowShell(pages, settings, edition, pages.setCurrentIndex)
                shell.setStyleSheet(WORKSPACE_STYLE)
                return shell, pages

            shell, pages = create("local")
            self.assertEqual(pages.count(), 4)
            self.assertFalse(shell.header.badge.isHidden())
            for index, button in enumerate(shell.navigation_buttons):
                button.click()
                self.assertEqual(pages.currentIndex(), index)
                self.assertEqual(shell.header.title.text(), PAGE_TITLES[index])
                self.assertTrue(button.isChecked())
                self.assertFalse(button.icon().isNull())
            self.assertTrue(pages.widget(0).layout().itemAt(0).widget().isHidden())
            self.assertFalse(pages.widget(3).layout().itemAt(0).widget().isHidden())
            shell.header.notes_button.click()
            self.assertFalse(shell._release_dialog.isModal())
            self.assertTrue(shell.header.badge.isHidden())
            first = shell._release_dialog
            shell.open_release_notes()
            self.assertIs(first, shell._release_dialog)
            first.close()
            again, _ = create("local")
            cloud, _ = create("cloud")
            self.assertTrue(again.header.badge.isHidden())
            self.assertFalse(cloud.header.badge.isHidden())
            for widget in (shell, again, cloud):
                widget.close()

    def test_bell_and_soft_colors(self):
        """消息图标随包可读，旧深色侧栏已移除，页面使用中性浅色衔接。"""
        self.assertFalse(navigation_icon("cil-bell.png").isNull())
        self.assertNotIn("#1f2d3d", WORKSPACE_STYLE)
        self.assertIn("QWidget#workspaceHeader", WORKSPACE_STYLE)

    def test_flat_combo_keyboard_and_disable(self):
        """下拉框仅改外观，原有键盘选择、信号与连接后的禁用行为仍保留。"""
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        from app.gui.widgets.flat_combo_box import FlatComboBox
        combo = FlatComboBox()
        combo.addItems(["A", "B"])
        values = []
        combo.currentIndexChanged.connect(values.append)
        QTest.keyClick(combo, Qt.Key.Key_Down)
        self.assertEqual(combo.currentIndex(), 1)
        self.assertEqual(values, [1])
        combo.setEnabled(False)
        self.assertFalse(combo.isEnabled())
        combo.close()


if __name__ == "__main__":
    unittest.main()
