"""受控管理员初始化入口；仅导入既有私钥到Windows保管库，不生成或导出私钥文件。"""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "Local/CanPython_Local"), str(ROOT / "Tools/CanAuditViewer")]
from cryptography.hazmat.primitives import serialization
from admin_tool.auto_keys import install_existing_key


def main():
    """只接受管理员显式提供的原密钥路径；缺失/类型或配对错误立即拒绝。"""
    import argparse
    import getpass
    parser = argparse.ArgumentParser(description="将原管理员私钥导入当前Windows凭据保管库")
    parser.add_argument("purpose", choices=("signing", "recovery"))
    parser.add_argument("existing_key", type=Path)
    args = parser.parse_args()
    path = args.existing_key
    if not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("原管理员密钥不存在或文件过大")
    if path.suffix.lower() == ".dpapi":
        if args.purpose != "recovery":
            raise ValueError("该DPAPI格式只用于日志恢复私钥")
        from viewer.admin_keys import load_private_key
        key = load_private_key(path)
    else:
        raw = path.read_bytes()
        try:
            key = serialization.load_pem_private_key(raw, password=None)
        except TypeError:
            password = getpass.getpass("原私钥备份密码：").encode()
            key = serialization.load_pem_private_key(raw, password=password)
    installed = install_existing_key(args.purpose, key)
    print("管理员凭据已保存，未生成密钥文件" if installed else "匹配凭据已存在，未覆盖")


if __name__ == "__main__":
    main()
