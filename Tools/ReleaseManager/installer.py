"""仅构建测试安装包：绑定已校验候选EXE，不安装服务或携带用户数据。"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from .config import ROOT, PROJECTS
from .builder import verify_exe
from .installer_template import TEMPLATE
from .versioning import assert_consistent
import pefile

TOOL_SHA256 = "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8"


def quote(value):
    """固定模板值按NSIS规则转义，禁止源路径变成脚本指令。"""
    text = str(value)
    if "\n" in text or "\r" in text:
        raise ValueError("安装包参数包含换行")
    return text.replace("$", "$$").replace('"', '$' + '\\' + '"')


def build_installer(product, candidate):
    """不进入正式发布流程；源EXE及产物全部限定在根build的候选目录中。"""
    if product != "viewer":
        raise ValueError("当前仅为签发/日志工具生成安装包；Local、Cloud只交付独立EXE")
    candidate = Path(candidate).resolve()
    if not candidate.is_relative_to((ROOT / "build").resolve()) or candidate.is_symlink():
        raise ValueError("测试安装包只能使用根build内候选目录")
    metadata = json.loads((candidate / "candidate-source.json").read_text(encoding="utf-8"))
    version = assert_consistent()
    if metadata.get("official_release") is not False or metadata.get("version") != version:
        raise ValueError("不是当前版本的测试候选")
    source = candidate / product / f"{PROJECTS[product][1]}_v{version}.exe"
    checks = json.loads((source.parent / "candidate-checks.json").read_text(encoding="utf-8"))
    if checks["status"] != "passed" or hashlib.sha256(source.read_bytes()).hexdigest() != checks["sha256"]:
        raise ValueError("候选EXE缺少匹配的成功自检")
    verify_exe(source, version)
    tool = ROOT / "build/installer-toolchain"
    archive = tool / "nsis-3.13.zip"
    if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != TOOL_SHA256:
        raise ValueError("缺少经校验的NSIS3.13便携工具链，请按INSTALLERS.md准备")
    compiler = tool / "nsis-3.13/makensis.exe"
    output_dir = candidate / "installers"
    output_dir.mkdir(exist_ok=True)
    output = output_dir / f"{PROJECTS[product][1]}_TestSetup_v{version}.exe"
    if output.exists():
        raise FileExistsError("安装包已存在，禁止覆盖旧测试包")
    values = {"PRODUCT": product, "TITLE": PROJECTS[product][1], "VERSION": version, "GIT_SHA": metadata["git_head"],
        "OUTPUT": output, "SOURCE": source, "EXE": source.name}
    script = TEMPLATE
    for key, value in values.items():
        script = script.replace("@@" + key + "@@", quote(value))
    spec = output_dir / (product + ".nsi")
    spec.write_text(script, encoding="utf-8-sig")
    with (output_dir / (product + "-build.log")).open("w", encoding="utf-8") as log:
        subprocess.run([str(compiler), "/V2", str(spec)], cwd=compiler.parent,
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    pe = pefile.PE(str(output))
    try:
        fields = {k.decode(): v.decode() for group in pe.FileInfo for item in group
            if hasattr(item, "StringTable") for table in item.StringTable for k, v in table.entries.items()}
        if (fields.get("Author") != "Zeng_weibo" or fields.get("CompanyName") != "Zeng_weibo"
                or fields.get("ProductVersion") != version or fields.get("FileVersion") != version):
            raise ValueError("安装包版本或署名属性不一致")
    finally:
        pe.close()
    report = {"product": product, "test_installer": True, "official_release": False, "version": version,
        "author": "Zeng_weibo", "path": str(output), "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "source_exe_sha256": checks["sha256"], "compiler": "NSIS3.13", "toolchain_archive_sha256": TOOL_SHA256,
        "program_directory_selectable": True, "database_location": "beside_executable"}
    (output_dir / (product + "-installer-checks.json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=("viewer",))
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    print(json.dumps(build_installer(args.product, args.candidate), ensure_ascii=False))
