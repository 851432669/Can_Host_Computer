# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from build_support import prune_pyinstaller_entries

datas = [
    ('firmware_key.hex', '.'),
    ('icons/cil-arrow-circle-bottom.png', 'icons'),
    ('icons/cil-link.png', 'icons'),
    ('icons/cil-user.png', 'icons'),
    ('icons/logo_420x420.png', 'icons'),
    ('app/auth/admin_public_key.pem', 'app/auth'),
]
binaries = []
hiddenimports = ['can.interfaces.pcan']
# ZCAN主库会按相对路径读取kerneldlls内的DLL、INI和设备属性XML，必须完整收集。
zcan_root = Path('drivers/zlg/zlgcan_x64')
if zcan_root.is_dir():
    runtime_files = [zcan_root / 'zlgcan.dll']
    runtime_files.extend((zcan_root / 'kerneldlls').rglob('*'))
    for zcan_file in runtime_files:
        if zcan_file.is_file():
            target_dir = Path('drivers/zlg/zlgcan_x64') / zcan_file.parent.relative_to(zcan_root)
            datas.append((str(zcan_file), str(target_dir)))


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
a.binaries = prune_pyinstaller_entries(a.binaries)
a.datas = prune_pyinstaller_entries(a.datas)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='CAN升级上位机',
    icon='icons/logo_app.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
