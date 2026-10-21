"""供三个 spec 调用：生成 Windows 文件版本、产品版本和源码提交标识。"""
import subprocess
import os
from pathlib import Path
from .config import ROOT, PROJECTS, RELEASE_AUTHOR, BEIJING
from datetime import datetime
from .versioning import assert_consistent, parse_version


def spec_metadata(product, spec_path):
    """构建层调用；只在 build 目录生成资源，不把 Git 私有路径或密钥打包。"""
    version = assert_consistent()
    sha = subprocess.check_output(
        [os.environ.get("CAN_RELEASE_GIT", "git"), "rev-parse", "HEAD"],
        cwd=ROOT, text=True).strip()
    name = f"{PROJECTS[product][1]}_v{version}"
    numbers = (*parse_version(version), 0)
    info = {
        "Author": RELEASE_AUTHOR, "CompanyName": RELEASE_AUTHOR,
        "LegalCopyright": f"Copyright (c) {datetime.now(BEIJING).year} {RELEASE_AUTHOR}",
        "FileDescription": PROJECTS[product][1], "FileVersion": version,
        "ProductName": PROJECTS[product][1], "ProductVersion": version,
        "OriginalFilename": name + ".exe", "Comments": f"Git {sha}",
    }
    strings = ",\n".join(f"StringStruct({key!r}, {value!r})" for key, value in info.items())
    resource = Path(spec_path) / "build/release_version.txt"
    resource.parent.mkdir(parents=True, exist_ok=True)
    resource.write_text(
        "VSVersionInfo(ffi=FixedFileInfo("
        f"filevers={numbers!r}, prodvers={numbers!r}, "
        "mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)), "
        "kids=[StringFileInfo([StringTable('080404B0', ["
        f"{strings}])]), VarFileInfo([VarStruct('Translation', [2052,1200])])])",
        encoding="utf-8")
    return name, str(resource)
