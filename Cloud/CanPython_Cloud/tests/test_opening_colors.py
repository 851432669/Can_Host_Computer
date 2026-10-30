"""两套浅色、材质和自然退场回归；只读资源，设置与窗口均使用临时对象。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from PyQt6.QtCore import QAbstractAnimation, QSettings, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow

from app.gui.opening_assets import OpeningAssets
from app.gui.opening_overlay import OpeningOverlay
from app.gui.opening_palette import PALETTES, PALETTE_SETTING, resolve_palette
from app.gui.opening_scene import OpeningScene
from app.gui.resources import gui_asset_path


class OpeningColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def render(self, scene, t, exit_ms=0):
        image = QImage(1280, 800, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        scene.paint(painter, image.rect(), t, exit_ms)
        painter.end()
        return image

    def test_two_palettes_start_and_end_at_their_own_light_background(self):
        for key, palette in PALETTES.items():
            scene = OpeningScene(OpeningAssets(gui_asset_path("opening_frames.dat"), key))
            first = self.render(scene, 0)
            final = self.render(scene, 5040, 800)
            for x, y in ((0, 0), (640, 400), (640, 520), (20, 790)):
                self.assertEqual(first.pixelColor(x, y).name().upper(), palette.background)
                self.assertEqual(final.pixelColor(x, y).name().upper(), palette.background)
            full = self.render(scene, 5040)
            middle = self.render(scene, 5040, 400)
            self.assertNotEqual(full, middle)
            self.assertNotEqual(middle, final)

    def test_schemes_have_distinct_aurora_but_keep_original_image_geometry(self):
        assets = [OpeningAssets(gui_asset_path("opening_frames.dat"), key) for key in PALETTES]
        self.assertEqual(assets[0].background.size(), assets[1].background.size())
        self.assertNotEqual(assets[0].background.toImage(), assets[1].background.toImage())
        self.assertEqual(assets[0].logo.toImage(), assets[1].logo.toImage())
        self.assertEqual(assets[0].wordmark, assets[1].wordmark)

    def test_material_keeps_logo_alpha_sharp_and_glow_outside_silhouette(self):
        assets = OpeningAssets(gui_asset_path("opening_frames.dat"))
        raw = assets.logo.toImage()
        vector = QImage(raw.size(), QImage.Format.Format_ARGB32_Premultiplied)
        vector.fill(Qt.GlobalColor.transparent)
        painter = QPainter(vector)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(Qt.GlobalColor.white)
        for path, *_ in assets.lighting.paths:
            painter.drawPath(path)
        painter.end()
        intersection = union = 0
        for y in range(raw.height()):
            for x in range(raw.width()):
                a, b = raw.pixelColor(x,y).alpha() >= 128, vector.pixelColor(x,y).alpha() >= 128
                intersection += a and b
                union += a or b
        self.assertGreater(intersection / union, .98)
        glow = assets.lighting.glow.toImage()
        self.assertGreater(glow.width(), raw.width())
        outside = [glow.pixelColor(x + 100, y + 100).alpha()
                   for y in range(0, raw.height(), 4) for x in range(0, raw.width(), 4)
                   if raw.pixelColor(x, y).alpha() == 0]
        self.assertGreater(max(outside), 10)
        self.assertLess(glow.pixelColor(0, 0).alpha(), 2)

    def test_existing_gui_settings_select_silver_without_writing_new_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            window = QMainWindow()
            window._settings = QSettings(str(Path(folder) / "gui.ini"), QSettings.Format.IniFormat)
            window._settings.setValue(PALETTE_SETTING, "silver_electric_blue")
            window._settings.sync()
            original = Path(window._settings.fileName()).read_bytes()
            overlay = OpeningOverlay(window)
            self.assertEqual(overlay._assets.palette.name, "银灰电蓝")
            self.assertEqual(Path(window._settings.fileName()).read_bytes(), original)
            overlay._dispose()
            window.deleteLater()

    def test_unknown_palette_uses_default(self):
        for value in ("old-theme", None, ["invalid"]):
            self.assertEqual(resolve_palette(value).name, "银灰电蓝")

    def test_initial_logo_has_no_black_silhouette(self):
        scene = OpeningScene(OpeningAssets(gui_asset_path("opening_frames.dat")))
        image = self.render(scene, 2400)
        for y in range(335, 420):
            for x in range(550, 730):
                self.assertGreater(image.pixelColor(x,y).lightness(), 90)

    def test_natural_exit_holds_workspace_until_retreat_and_crossfade_finish(self):
        window = QMainWindow()
        workspace = QLabel("临时工作台")
        window.setCentralWidget(workspace)
        overlay = OpeningOverlay(window)
        window.show()
        clock = overlay._clock = Mock()
        try:
            for elapsed in (5040, 5440, 5839):
                clock.elapsed.return_value = elapsed
                overlay._advance()
                self.assertFalse(workspace.isEnabled())
                self.assertFalse(overlay._ending)
                self.assertEqual(overlay._fade.state(), QAbstractAnimation.State.Stopped)
            clock.elapsed.return_value = 5840
            overlay._advance()
            self.assertTrue(overlay._ending)
            self.assertFalse(workspace.isEnabled())
            QTest.qWait(260)
            self.assertTrue(workspace.isEnabled())
            self.assertIsNone(window.findChild(OpeningOverlay))
        finally:
            window.close()
            window.deleteLater()

    def test_closing_during_retreat_cancels_every_timer(self):
        window = QMainWindow()
        overlay = OpeningOverlay(window)
        window.show()
        overlay.start()
        overlay._clock = Mock()
        overlay._clock.elapsed.return_value = 5440
        overlay._advance()
        window.close()
        self.assertFalse(overlay._active)
        self.assertFalse(overlay._timer.isActive())
        QTest.qWait(30)
        self.assertFalse(window.isVisible())
        window.deleteLater()
