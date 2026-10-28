# -*- mode: python ; coding: utf-8 -*-
"""独立发行包仅包含读取、解密和ASC导出依赖，不携带CAN驱动或账号私钥。"""
from pathlib import Path
import sys

tool_root = Path(SPECPATH)
sys.path.insert(0, str(tool_root.resolve().parents[1]))
from Tools.ReleaseManager.build_metadata import spec_metadata
release_name, release_resource = spec_metadata('viewer', SPECPATH)
client_root = tool_root.parents[1] / "Local/CanPython_Local"
sys.path.insert(0, str(client_root))
from build_support import prune_pyinstaller_entries

analysis = Analysis(
    [str(tool_root / "main.py")],
    pathex=[str(tool_root), str(client_root), str(tool_root.parents[1] / "Local/LocalAuthAdmin")],
    binaries=[],
    datas=[(str(client_root / "app/software_release.json"), "app"),
           (str(client_root / "app/auth/admin_public_key.pem"), "app/auth"),
           (str(client_root / "icons/logo_app.ico"), "icons"),
           (str(client_root / "app/storage/audit_admin_public.pem"), "app/storage")],
    hiddenimports=["sqlcipher3.dbapi2"],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=["PyQt6.QtNetwork", "PyQt6.QtSvg", "PyQt6.QtPdf"],
    noarchive=False, optimize=0,
)
analysis.binaries = prune_pyinstaller_entries(analysis.binaries)
analysis.datas = prune_pyinstaller_entries(analysis.datas)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, analysis.binaries, analysis.datas, [],
    name=release_name, version=release_resource, icon=str(client_root / "icons/logo_app.ico"),
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    console=False, disable_windowed_traceback=False,
)
