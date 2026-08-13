"""Local 登录窗口动态背景的刷新率与生命周期测试。"""

from __future__ import annotations

import math
import os
import unittest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.gui.login_window import (  # noqa: E402
    AnimatedGradientWidget,
    animation_timing,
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


if __name__ == "__main__":
    unittest.main()
