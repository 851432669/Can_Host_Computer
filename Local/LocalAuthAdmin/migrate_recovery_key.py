"""原电脑到接收电脑的一次性恢复凭据迁移；不创建、导出或显示私钥文件。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from admin_tool.credential_vault import read_secret, store_secret
from admin_tool.key_transfer import (REQUEST, RESPONSE, new_receiver, verification_code,
    encrypt_existing, decrypt_response, public_raw, validate_challenge)
from admin_tool.migration_windows import read_clipboard, write_clipboard, unprotect_original


def configured_public():
    """独立配发目录只含公钥和迁移源码；原仓库运行使用原公钥。"""
    home = Path(__file__).resolve().parent
    path = home / "audit_admin_public.pem"
    if not path.is_file():
        path = home.parents[1] / "Local/CanPython_Local/app/storage/audit_admin_public.pem"
    public = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(public, X25519PublicKey):
        raise ValueError("日志恢复公钥类型无效")
    return public


def credential_target(public):
    return "CanHostComputer/Admin/recovery/v1/" + hashlib.sha256(public_raw(public)).hexdigest()


def find_original(source_root, public):
    """先查原Windows保管库，再仅在用户指定CAN目录搜索既有DPAPI文件。"""
    existing = read_secret(credential_target(public))
    if existing is not None and len(existing) == 32:
        if public_raw(X25519PrivateKey.from_private_bytes(existing).public_key()) == public_raw(public):
            return existing
    root = source_root.resolve()
    if not root.is_dir() or root == Path(root.anchor):
        raise ValueError("请提供原电脑的CAN工程目录，不能搜索整个磁盘")
    for folder, children, files in os.walk(root, followlinks=False):
        children[:] = [n for n in children if n not in {".git", ".venv", "build", "__pycache__"}]
        if "audit_admin_private.dpapi" not in files:
            continue
        candidate = Path(folder) / "audit_admin_private.dpapi"
        if candidate.is_symlink():
            continue
        try:
            raw = unprotect_original(candidate)
            if public_raw(X25519PrivateKey.from_private_bytes(raw).public_key()) == public_raw(public):
                return raw
        except (ValueError, OSError):
            continue
    raise ValueError("指定目录中没有当前Windows用户可解锁且匹配原公钥的日志恢复私钥")


def receive(public, timeout):
    """显式启动才占用剪贴板；只在成功后写入保管库，不留恢复钥文件。"""
    private, challenge = new_receiver(public, timeout=timeout)
    write_clipboard(json.dumps(challenge))
    print("接收电脑校验码：" + verification_code(challenge), flush=True)
    print("请在原电脑运行send，并手动输入以上校验码；无需复制任何私钥文本。", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = read_clipboard()
        if text:
            try:
                response = json.loads(text)
            except (ValueError, TypeError):
                response = None
            if isinstance(response, dict) and response.get("format") == RESPONSE and response.get("id") == challenge["id"]:
                raw = decrypt_response(private, challenge, response, public)
                installed = store_secret(credential_target(public), raw)
                if read_clipboard() == text:
                    write_clipboard("")
                print("恢复凭据已保存，未生成密钥文件" if installed else "匹配凭据已存在，未覆盖", flush=True)
                return
        time.sleep(0.5)
    raise ValueError("迁移等待超时，临时密钥已失效，请重新发起")


def send(public, source_root):
    """原电脑先确认接收方，解锁原文件后只把一次性密文放入共享剪贴板。"""
    try:
        challenge = json.loads(read_clipboard())
    except (ValueError, TypeError) as exc:
        raise ValueError("剪贴板中没有接收电脑发起的迁移请求") from exc
    validate_challenge(challenge, public)
    code = input("请输入接收电脑控制台显示的16位校验码：")
    # 核对前不读取原私钥。
    import hmac
    if not hmac.compare_digest(code.strip().upper(), verification_code(challenge)):
        raise ValueError("校验码不一致，未读取原私钥")
    raw = find_original(source_root, public)
    response = encrypt_existing(raw, challenge, public, code)
    write_clipboard(json.dumps(response))
    print("一次性加密响应已放入剪贴板，请等待接收电脑确认成功。未生成密钥文件。")


def wait_for_receiver(public, timeout):
    """先在原电脑运行，避免随后复制启动命令覆盖PowerToys共享剪贴板的挑战。"""
    if not 30 <= timeout <= 600:
        raise ValueError("迁移等待时间须为30至600秒")
    print("等待接收电脑发起迁移，请保持PowerToys剪贴板共享开启。", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            value = json.loads(read_clipboard())
            if isinstance(value, dict) and value.get("format") == REQUEST:
                validate_challenge(value, public)
                return
        except (ValueError, TypeError):
            pass
        time.sleep(0.5)
    raise ValueError("没有收到有效迁移请求，请检查共享剪贴板或重新发起")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("receive", "send"))
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise ValueError("迁移只支持Windows")
    public = configured_public()
    if args.mode == "receive":
        receive(public, args.timeout)
    elif args.source_root is not None:
        wait_for_receiver(public, args.timeout)
        send(public, args.source_root)
    else:
        parser.error("原电脑send需要--source-root指定CAN目录")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        print("迁移未完成：" + str(error), file=sys.stderr)
        raise SystemExit(1)
