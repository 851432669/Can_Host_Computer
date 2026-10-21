"""Local 登录窗口动态背景的刷新率与生命周期测试。"""

from __future__ import annotations

import math
import os
from pathlib import Path
import unittest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton  # noqa: E402

from app.gui.login_window import (  # noqa: E402
    AnimatedGradientWidget,
    LoginWindow,
    animation_timing,
)
from app.gui.gradient_mesh import load_gradient_mesh  # noqa: E402


class LoginAnimationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_refresh_rate_is_clamped_to_supported_range(self) -> None:
        cases = (
            (30.0, (60, 17)),
            (60.0, (60, 17)),
            (120.0, (120, 8)),
            (144.0, (144, 7)),
            (240.0, (144, 7)),
            (0.0, (60, 17)),
            (-1.0, (60, 17)),
            (math.nan, (60, 17)),
        )
        for refresh_rate, expected in cases:
            with self.subTest(refresh_rate=refresh_rate):
                self.assertEqual(animation_timing(refresh_rate), expected)

    def test_animation_runs_only_while_visible(self) -> None:
        widget = AnimatedGradientWidget()
        self.assertFalse(widget.timer.isActive())
        self.assertEqual(widget.timer.timerType(), Qt.TimerType.PreciseTimer)

        widget.resize(410, 590)
        widget._on_application_state_changed(Qt.ApplicationState.ApplicationActive)
        widget.show()
        self.application.processEvents()
        self.assertTrue(widget.timer.isActive())

        widget._on_application_state_changed(Qt.ApplicationState.ApplicationInactive)
        self.assertFalse(widget.timer.isActive())
        widget._on_application_state_changed(Qt.ApplicationState.ApplicationActive)
        self.assertTrue(widget.timer.isActive())

        widget.hide()
        self.application.processEvents()
        self.assertFalse(widget.timer.isActive())
        widget.deleteLater()

    def test_background_resource_has_expected_recording_duration(self) -> None:
        """缺少打包资源时不能让静态降级背景冒充正常动画。"""
        mesh = load_gradient_mesh()
        self.assertEqual((mesh.width, mesh.height), (13, 19))
        self.assertEqual(mesh.duration, 30.0)
        self.assertEqual(mesh.step, .5)

    def test_child_background_pauses_when_parent_window_is_minimized(self) -> None:
        """登录页把背景放在子控件中，不能只验证顶层背景。"""
        window = QMainWindow()
        widget = AnimatedGradientWidget()
        window.setCentralWidget(widget)
        widget.resize(410, 590)
        widget._on_application_state_changed(Qt.ApplicationState.ApplicationActive)
        window.show()
        self.application.processEvents()
        self.assertTrue(widget.timer.isActive())
        window.showMinimized()
        self.application.processEvents()
        self.assertFalse(widget.timer.isActive())
        paused_position = widget._position_seconds
        QTest.qWait(100)
        window.showNormal()
        self.application.processEvents()
        self.assertTrue(widget.timer.isActive())
        self.assertAlmostEqual(widget._position_seconds, paused_position, delta=.05)
        window.close()
        window.deleteLater()

    def test_animation_stops_while_window_is_minimized(self) -> None:
        widget = AnimatedGradientWidget()
        widget.resize(410, 590)
        widget._on_application_state_changed(Qt.ApplicationState.ApplicationActive)
        widget.show()
        self.application.processEvents()
        self.assertTrue(widget.timer.isActive())

        widget.showMinimized()
        self.application.processEvents()
        self.assertTrue(widget.isMinimized())
        self.assertFalse(widget.timer.isActive())
        widget.close()
        widget.deleteLater()

    @staticmethod
    def _render_background(seconds: float) -> QImage:
        widget = AnimatedGradientWidget()
        widget.resize(320, 460)
        widget.set_animation_time(seconds)
        rendered = QImage(
            widget.size(), QImage.Format.Format_ARGB32_Premultiplied,
        )
        painter = QPainter(rendered)
        widget.render(painter)
        painter.end()
        widget.deleteLater()
        return rendered

    def test_palette_matches_recorded_pale_cyan_and_white_regions(self) -> None:
        """检查录屏第六秒的可见背景，不再接受旧版的浓粉色光晕。"""
        rendered = self._render_background(6.0)
        samples = (
            ((20, 35), (223, 242, 254)),
            ((160, 20), (230, 248, 255)),
            ((280, 80), (230, 242, 255)),
            ((20, 180), (234, 242, 255)),
            ((300, 240), (241, 243, 255)),
            ((20, 360), (255, 252, 255)),
            ((160, 440), (255, 255, 255)),
        )
        for (x, y), expected in samples:
            color = rendered.pixelColor(x, y)
            actual = (color.red(), color.green(), color.blue())
            with self.subTest(point=(x, y)):
                self.assertLessEqual(max(abs(a - b) for a, b in zip(actual, expected)), 7)

    def test_color_field_moves_and_loop_transition_is_continuous(self) -> None:
        """背景必须随时间改变，但循环边界不能出现一次明显闪烁。"""
        start = self._render_background(0.0)
        later = self._render_background(1.0)
        differences = []
        for y in range(20, 450, 40):
            for x in range(20, 310, 40):
                differences.append(abs(start.pixelColor(x, y).red() - later.pixelColor(x, y).red()))
        self.assertGreater(sum(differences) / len(differences), 2.0)
        mesh = load_gradient_mesh()
        before, after = mesh.rgba_at(mesh.cycle_seconds - .001), mesh.rgba_at(.001)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(before, after)), 1)

    def test_login_page_only_offers_authorization_file_import(self) -> None:
        window = LoginWindow(object(), lambda _session: None, Path("missing.ico"))
        login_page = window.pages.widget(0)
        button_texts = [
            button.text() for button in login_page.findChildren(QPushButton)
        ]

        self.assertNotIn("生成授权登录申请", button_texts)
        self.assertEqual(button_texts.count("导入授权文件"), 1)
        window.close()
        window.deleteLater()

    def test_logo_uses_high_resolution_png_even_when_window_icon_is_missing(self) -> None:
        """页面标识不依赖 ICO 默认帧，高清资源缺失或缩放回退应被测试发现。"""
        window = LoginWindow(object(), lambda _session: None, Path("missing.ico"))
        logos = [label.pixmap() for label in window.findChildren(QLabel)
                 if label.pixmap() is not None and not label.pixmap().isNull()]
        self.assertTrue(logos)
        self.assertGreaterEqual(logos[0].width(), 74)
        self.assertEqual(round(logos[0].width() / logos[0].devicePixelRatio()), 74)
        window.close()
        window.deleteLater()


if __name__ == "__main__":
    unittest.main()
