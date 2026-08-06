# -*- mode: python ; coding: utf-8 -*-
a = Analysis(
    ['version_manager.py'],
    pathex=[],
    binaries=[],
    datas=[('../CanPython/icons/logo_16x16.png', 'icons')],
    hiddenimports=[],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [], name='STM32固件版本管理器',
    icon='../CanPython/icons/logo_16x16.ico',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    console=False, disable_windowed_traceback=False, argv_emulation=False,
    target_arch=None, codesign_identity=None, entitlements_file=None,
)
