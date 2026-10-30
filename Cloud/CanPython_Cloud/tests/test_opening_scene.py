"""高清分层开场场景的资源及设备像素回归，不创建账号或设备连接。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication
from app.gui.opening_assets import OpeningAssets
from app.gui.resources import gui_asset_path


class OpeningSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_asset_has_original_resolution_and_no_baked_low_resolution_frames(self):
        assets = OpeningAssets(gui_asset_path("opening_frames.dat"))
        self.assertEqual(assets.duration_ms, 5040)
        self.assertGreaterEqual(assets.background.width(), 1920)
        self.assertGreaterEqual(assets.wordmark.elementCount(), 300)
        self.assertGreaterEqual(assets.wordmark.boundingRect().width(), 700)
        self.assertGreaterEqual(assets.logo.width(), 400)

    def test_background_fills_wide_window_at_both_edges(self):
        """宽高比不同也不能把两边留成纯黑色的等比缩放留白。"""
        from app.gui.opening_scene import OpeningScene
        scene = OpeningScene(OpeningAssets(gui_asset_path("opening_frames.dat")))
        for width, height in ((1280, 800), (1040, 700)):
            image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            painter = QPainter(image)
            scene.paint(painter, image.rect(), 4000)
            painter.end()
            for x in (1, width - 2):
                self.assertGreater(image.pixelColor(x, height - 10).lightness(), 10)

    def test_scene_renders_directly_at_two_times_device_pixel_ratio(self):
        """高 DPI 直接绘制物理像素，不对 960x640 截图做二次放大。"""
        from app.gui.opening_scene import OpeningScene
        from PyQt6.QtCore import QRect
        image = QImage(2560, 1600, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(2)
        painter = QPainter(image)
        OpeningScene(OpeningAssets(gui_asset_path("opening_frames.dat"))).paint(
            painter, QRect(0, 0, 1280, 800), 4000)
        painter.end()
        self.assertEqual(image.devicePixelRatio(), 2)
        self.assertGreater(image.pixelColor(1280, 1040).lightness(), 10)

    def test_invalid_logo_structure_falls_back_before_disabling_workspace(self):
        import json
        import tempfile
        from pathlib import Path
        from zipfile import ZipFile
        from PyQt6.QtWidgets import QLabel, QMainWindow
        from app.gui.opening_overlay import OpeningOverlay
        with ZipFile(gui_asset_path("opening_frames.dat")) as source:
            entries = {name: source.read(name) for name in source.namelist()}
        for value in ([], {"format": "QPAINTER_LOGO_V1", "width": 0, "height": 193, "paths": []}):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "broken.dat"
                with ZipFile(path, "w") as archive:
                    for name, data in entries.items():
                        archive.writestr(name, json.dumps(value) if name == "logo.json" else data)
                window = QMainWindow()
                workspace = QLabel("临时工作台")
                window.setCentralWidget(workspace)
                overlay = OpeningOverlay(window, path)
                self.assertFalse(overlay.available)
                self.assertTrue(workspace.isEnabled())
                window.close()
                window.deleteLater()


if __name__ == "__main__":
    unittest.main()
