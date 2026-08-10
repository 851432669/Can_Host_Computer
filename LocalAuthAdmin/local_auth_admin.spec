# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path('..')
a = Analysis(
    ['main.py'],
    pathex=[str(root / 'CanPython')],
    datas=[(str(root / 'CanPython' / 'icons' / 'logo_16x16.png'), 'icons')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='CAN本地授权签发工具',
    icon=str(root / 'CanPython' / 'icons' / 'logo_16x16.ico'),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
