"""生成服务器许可证签名密钥，并导出上位机只读公钥。"""

from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


ROOT = Path(__file__).resolve().parents[1]
PRIVATE_PATH = ROOT / "secrets" / "license_private_key.pem"
PUBLIC_PATH = ROOT / "CanPython_Cloud" / "app" / "cloud_auth" / "license_public_key.pem"


def main() -> None:
    if PRIVATE_PATH.exists():
        print(f"私钥已存在，未覆盖：{PRIVATE_PATH}")
        return
    key = Ed25519PrivateKey.generate()
    PRIVATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_PATH.parent.mkdir(parents=True, exist_ok=True)
    PRIVATE_PATH.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    PUBLIC_PATH.write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    print(f"已生成服务器私钥：{PRIVATE_PATH}")
    print(f"已导出上位机公钥：{PUBLIC_PATH}")


if __name__ == "__main__":
    main()
