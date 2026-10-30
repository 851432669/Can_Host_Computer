# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys
sys.path.insert(0, str(Path(SPECPATH).resolve().parents[1]))
from Tools.ReleaseManager.build_metadata import spec_metadata
release_name, release_resource = spec_metadata('local', SPECPATH)

from build_support import prune_pyinstaller_entries
import os
from Tools.ReleaseManager.native_packaging import seal_analysis

datas = [
    (str(Path(SPECPATH).resolve().parents[1] / 'CHANGELOG.md'), 'release'),
    ('icons/cil-bell.png', 'icons'),
    ('app/software_release.json', 'app'),
    ('app/storage/audit_admin_public.pem', 'app/storage'),
    ('icons/cil-arrow-circle-bottom.png', 'icons'),
    ('icons/cil-link.png', 'icons'),
    ('icons/cil-user.png', 'icons'),
    ('icons/cil-power-standby.png', 'icons'),
    ('icons/logo_420x420.png', 'icons'),
    ('icons/logo_app.ico', 'icons'),
    ('app/gui/assets/qq_background_mesh.json', 'app/gui/assets'),
    ('app/gui/assets/opening_frames.dat', 'app/gui/assets'),
    ('app/auth/admin_public_key.pem', 'app/auth'),
]
binaries = []
samples_root = Path('../../Can_App/MDK-ARM/CAN')
for sample in (samples_root / 'Primary/CAN_App_Primary.hex',
               samples_root / 'Primary_Blink/CAN_App_Primary_Blink.hex'):
    if sample.is_file():
        datas.append((str(sample), 'simulation_samples'))
hiddenimports = ['can.interfaces.pcan', 'sqlcipher3.dbapi2']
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
seal_analysis(a, 'local', os.environ.get('CAN_NATIVE_MANIFEST'))
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=release_name,
    version=release_resource,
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
