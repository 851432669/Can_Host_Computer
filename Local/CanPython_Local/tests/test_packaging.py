from __future__ import annotations

import unittest


class PackagingFilterTest(unittest.TestCase):
    def test_keeps_runtime_and_drops_only_unused_qt_assets(self) -> None:
        from build_support import prune_pyinstaller_entries

        entries = [
            ("PyQt6\\Qt6\\plugins\\platforms\\qwindows.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\plugins\\imageformats\\qico.dll", "src", "BINARY"),
            ("drivers\\zlg\\zlgcan_x64\\zlgcan.dll", "src", "DATA"),
            ("app\\auth\\admin_public_key.pem", "src", "DATA"),
            ("PyQt6\\Qt6\\bin\\opengl32sw.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\plugins\\platforms\\qoffscreen.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\plugins\\platforms\\qminimal.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\plugins\\imageformats\\qpdf.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\plugins\\imageformats\\qjpeg.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\plugins\\iconengines\\qsvgicon.dll", "src", "BINARY"),
            ("PyQt6\\Qt6\\translations\\qtbase_zh_CN.qm", "src", "DATA"),
            ("Qt6Pdf.dll", "src", "BINARY"),
            ("Qt6Network.dll", "src", "BINARY"),
            ("Qt6Svg.dll", "src", "BINARY"),
        ]

        kept = prune_pyinstaller_entries(entries)
        names = {entry[0].replace("\\", "/") for entry in kept}

        self.assertIn("PyQt6/Qt6/plugins/platforms/qwindows.dll", names)
        self.assertIn("PyQt6/Qt6/plugins/imageformats/qico.dll", names)
        self.assertIn("drivers/zlg/zlgcan_x64/zlgcan.dll", names)
        self.assertIn("app/auth/admin_public_key.pem", names)
        self.assertNotIn("PyQt6/Qt6/bin/opengl32sw.dll", names)
        self.assertNotIn("PyQt6/Qt6/plugins/platforms/qoffscreen.dll", names)
        self.assertNotIn("PyQt6/Qt6/plugins/platforms/qminimal.dll", names)
        self.assertNotIn("PyQt6/Qt6/plugins/imageformats/qpdf.dll", names)
        self.assertNotIn("PyQt6/Qt6/plugins/imageformats/qjpeg.dll", names)
        self.assertNotIn("PyQt6/Qt6/plugins/iconengines/qsvgicon.dll", names)
        self.assertNotIn("PyQt6/Qt6/translations/qtbase_zh_CN.qm", names)
        self.assertNotIn("Qt6Pdf.dll", names)
        self.assertNotIn("Qt6Network.dll", names)
        self.assertNotIn("Qt6Svg.dll", names)


if __name__ == "__main__":
    unittest.main()
