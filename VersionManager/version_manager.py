"""STM32 Boot/App A/B 固件版本管理器。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication, QGridLayout, QGroupBox, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)


def find_project_root() -> Path:
    candidates = [Path(__file__).resolve(), Path(sys.executable).resolve(), Path.cwd()]
    for item in candidates:
        for parent in (item.parent, *item.parents):
            if (parent / "Can_Boot").is_dir() and (parent / "Can_App").is_dir():
                return parent
    raise RuntimeError("找不到Can项目根目录，请把软件放在Can目录或其子目录中")


def application_icon_path() -> Path:
    """返回源码或打包环境中的统一应用图标。"""
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    bundled_icon = bundle_root / "icons" / "logo_16x16.png"
    if bundled_icon.is_file():
        return bundled_icon
    return find_project_root() / "CanPython" / "icons" / "logo_16x16.png"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载版本脚本：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VersionManager(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.root = find_project_root()
        self.boot_tool = load_module(
            self.root / "Can_Boot" / "tools" / "boot_version.py", "boot_version_tool")
        self.app_tool = load_module(
            self.root / "Can_App" / "tools" / "app_version.py", "app_version_tool")
        self.setWindowTitle("STM32 固件版本管理器")
        self.setWindowIcon(QIcon(str(application_icon_path())))
        self.resize(720, 280)
        self._fields: dict[str, QLineEdit] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root_widget = QWidget()
        self.setCentralWidget(root_widget)
        layout = QVBoxLayout(root_widget)
        layout.addWidget(QLabel("版本修改后点击“保存并生成”，Keil构建时也会自动生成对应头文件。"))
        group = QGroupBox("固件版本")
        grid = QGridLayout(group)
        grid.addWidget(QLabel("目标"), 0, 0)
        grid.addWidget(QLabel("当前版本"), 0, 1)
        grid.addWidget(QLabel("操作"), 0, 2)
        for row, target in enumerate(("Bootloader", "App A", "App B"), 1):
            grid.addWidget(QLabel(target), row, 0)
            field = QLineEdit()
            field.setPlaceholderText("major.minor.patch，例如 1.2.3")
            self._fields[target] = field
            grid.addWidget(field, row, 1)
            buttons = QWidget()
            button_grid = QGridLayout(buttons)
            button_grid.setContentsMargins(0, 0, 0, 0)
            for col, part in enumerate(("major", "minor", "patch")):
                button = QPushButton(f"+{part}")
                button.clicked.connect(lambda _checked=False, t=target, p=part: self.bump(t, p))
                button_grid.addWidget(button, 0, col)
            save = QPushButton("保存并生成")
            save.clicked.connect(lambda _checked=False, t=target: self.save_target(t))
            button_grid.addWidget(save, 0, 3)
            grid.addWidget(buttons, row, 2)
        layout.addWidget(group)
        self.status = QLabel()
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.status)
        all_button = QPushButton("重新生成全部头文件")
        all_button.clicked.connect(self.generate_all)
        layout.addWidget(all_button)

    def refresh(self) -> None:
        boot = self.boot_tool.load_version()
        apps = self.app_tool.load_versions()
        self._fields["Bootloader"].setText(".".join(map(str, boot)))
        self._fields["App A"].setText(".".join(map(str, apps["A"])))
        self._fields["App B"].setText(".".join(map(str, apps["B"])))
        self.status.setText(f"项目目录：{self.root}")

    def save_target(self, target: str) -> None:
        try:
            text = self._fields[target].text().strip()
            if target == "Bootloader":
                version = self.boot_tool.parse_version(text)
                self.boot_tool.save_version(version)
                self.boot_tool.generate(version)
            else:
                versions = self.app_tool.load_versions()
                versions[target[-1]] = self.app_tool.parse_version(text)
                self.app_tool.save_versions(versions)
                self.app_tool.generate(versions)
            self.refresh()
            self.status.setText(f"已生成 {target} 版本文件")
        except Exception as exc:
            QMessageBox.critical(self, "版本格式或生成失败", str(exc))

    def bump(self, target: str, part: str) -> None:
        try:
            if target == "Bootloader":
                version = self.boot_tool.load_version()
                major, minor, patch = version
                new = ((major + 1, 0, 0) if part == "major" else
                       (major, minor + 1, 0) if part == "minor" else
                       (major, minor, patch + 1))
                self.boot_tool.save_version(new)
                self.boot_tool.generate(new)
            else:
                versions = self.app_tool.load_versions()
                slot = target[-1]
                major, minor, patch = versions[slot]
                versions[slot] = ((major + 1, 0, 0) if part == "major" else
                                  (major, minor + 1, 0) if part == "minor" else
                                  (major, minor, patch + 1))
                self.app_tool.save_versions(versions)
                self.app_tool.generate(versions)
            self.refresh()
            self.status.setText(f"已递增 {target} 的 {part} 版本")
        except Exception as exc:
            QMessageBox.critical(self, "版本生成失败", str(exc))

    def generate_all(self) -> None:
        try:
            self.boot_tool.generate(self.boot_tool.load_version())
            self.app_tool.generate(self.app_tool.load_versions())
            self.status.setText("已重新生成 Bootloader 和 App A/B 版本头文件")
        except Exception as exc:
            QMessageBox.critical(self, "生成失败", str(exc))


def main() -> int:
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(QIcon(str(application_icon_path())))
    window = VersionManager()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
