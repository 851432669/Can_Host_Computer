"""Local 登录窗口动态背景的刷新率与生命周期测试。"""

from __future__ import annotations

import math
import os
from pathlib import Path
import unittest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton  # noqa: E402

from app.gui.login_window import (  # noqa: E402
    AnimatedGradientWidget,
    LoginWindow,
    animation_timing,
    light_layer_centers,
)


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

    def test_soft_light_layers_are_cached_between_frames(self) -> None:
        widget = AnimatedGradientWidget()
        widget.resize(410, 590)
        widget._on_application_state_changed(Qt.ApplicationState.ApplicationActive)
        widget.show()
        self.application.processEvents()

        self.assertEqual(len(widget._light_layers), 4)
        self.assertTrue(all(not layer.isNull() for layer in widget._light_layers))
        cache_keys = [layer.cacheKey() for layer in widget._light_layers]

        widget._advance()
        self.application.processEvents()
        self.assertEqual(
            [layer.cacheKey() for layer in widget._light_layers],
            cache_keys,
        )
        widget.close()
        widget.deleteLater()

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

    def test_background_contains_visible_ice_blue_and_soft_pink_regions(self) -> None:
        widget = AnimatedGradientWidget()
        widget.resize(410, 590)
        widget._elapsed.restart()

        rendered = QImage(
            widget.size(), QImage.Format.Format_ARGB32_Premultiplied,
        )
        painter = QPainter(rendered)
        widget.render(painter)
        painter.end()

        sample_points = tuple(
            (x, y)
            for y in (25, 100, 200, 300, 400, 500, 550)
            for x in (15, 95, 175, 255, 335, 395)
        )
        red_minus_blue = []
        for x, y in sample_points:
            color = rendered.pixelColor(x, y)
            red_minus_blue.append(color.red() - color.blue())

        self.assertLessEqual(min(red_minus_blue), -25)
        self.assertGreaterEqual(max(red_minus_blue), -5)
        self.assertGreaterEqual(
            max(red_minus_blue) - min(red_minus_blue), 20,
        )
        widget.deleteLater()

    def test_primary_pink_region_moves_visibly_within_one_second(self) -> None:
        start = light_layer_centers(410, 590, 0.0)[0]
        after_one_second = light_layer_centers(410, 590, 1.0)[0]
        displacement = math.hypot(
            after_one_second[0] - start[0],
            after_one_second[1] - start[1],
        )
        self.assertGreaterEqual(displacement, 80.0)

    def test_pink_halo_is_larger_and_tracks_the_pink_core(self) -> None:
        widget = AnimatedGradientWidget()
        widget.resize(410, 590)
        widget.render(QImage(410, 590, QImage.Format.Format_ARGB32_Premultiplied))

        centers = light_layer_centers(410, 590, 2.0)
        self.assertEqual(centers[0], centers[1])
        self.assertGreater(
            widget._light_layers[0].width(),
            widget._light_layers[1].width(),
        )
        widget.deleteLater()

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


if __name__ == "__main__":
    unittest.main()
