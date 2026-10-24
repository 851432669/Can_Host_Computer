"""清单/签名边界测试共用夹具：合成 EXE 替身与临时签名密钥，不读取真实发行文件或私钥。

本模块只提供构造函数，不包含 TestCase，避免被 unittest discover 重复发现。"""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from Tools.ReleaseManager.config import PROJECTS

SIGNATURE_FORMAT = "CAN_DESKTOP_RELEASE_SIGNATURE_V1"


def build_release_tree(root):
    """在临时 root 下生成三款白名单 EXE 替身与合法清单，返回 (document, manifest_path)。"""
    files = []
    for directory, name, _ in PROJECTS.values():
        path = root / directory / "dist" / (name + "_v1.2.0.exe")
        path.parent.mkdir(parents=True)
        path.write_bytes(b"synthetic-not-an-executable")
        files.append({"path": path.relative_to(root).as_posix(),
                      "size": path.stat().st_size,
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    document = {"author": "Zeng_weibo", "version": "1.2.0", "git_tag": "v1.2.0",
                "git_commit": "a" * 40, "files": files}
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    return document, manifest


def write_manifest(root, document):
    """按测试需要改写清单内容；负向用例只写临时目录，不影响真实发布文件。"""
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    return manifest


def write_keypair(root, password=b"test-password"):
    """生成一次性 Ed25519 测试密钥对，密码加密私钥，不读取任何真实密钥文件。"""
    key = Ed25519PrivateKey.generate()
    private = root / "test-only-private.pem"
    public = root / "public.pem"
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(password)))
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    return key, private, public
