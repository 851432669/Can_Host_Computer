"""本地许可证安装与离线登录服务。"""

import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .crypto import decrypt_license
from .license_store import CloudLicenseStore
from .machine_keys import MachineKeyStore
from .models import CloudAuthSession
from .offline_password import verify_offline_password


def bundled_public_key_path() -> Path:
    """处理bundled public key path对应的业务流程。"""
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    candidate = root / "app" / "cloud_auth" / "license_public_key.pem"
    return candidate if candidate.exists() else Path(__file__).with_name("license_public_key.pem")


class CloudLicenseService:
    """集中实现 CloudLicense 相关业务规则与流程。"""
    def __init__(self, data_dir: Path | None = None,
                 signing_public_key: Ed25519PublicKey | None = None):
        """初始化 CloudLicenseService，保存依赖并建立默认状态。"""
        self.keys = MachineKeyStore(data_dir)
        self.store = CloudLicenseStore(data_dir)
        if signing_public_key is None:
            loaded = serialization.load_pem_public_key(bundled_public_key_path().read_bytes())
            if not isinstance(loaded, Ed25519PublicKey):
                raise ValueError("服务器许可证公钥类型错误")
            signing_public_key = loaded
        self.signing_public_key = signing_public_key

    def install(self, blob: bytes) -> Path:
        # 安装前完整解密验签，避免把损坏文件写成本机有效许可证。
        """验证许可证后将其保存到程序运行目录。"""
        self._decode(blob)
        return self.store.install(blob)

    def install_if_changed(self, blob: bytes) -> Path:
        """许可证内容发生变化时才验签并写盘，避免每次心跳重复写文件。"""
        try:
            if self.store.read_license() == blob:
                return self.store.license_path
        except ValueError:
            pass
        return self.install(blob)

    def _decode(self, blob: bytes) -> dict:
        """执行decode内部辅助逻辑。"""
        return decrypt_license(
            blob, self.keys.private_key(), self.signing_public_key, self.keys.machine_id
        )

    def offline_login(
        self, username: str, password: str, license_path: Path | None = None
    ) -> CloudAuthSession:
        """校验账号、密码、本机标识和离线许可证。"""
        blob = license_path.read_bytes() if license_path else self.store.read_license()
        payload = self._decode(blob)
        encoded = str(payload.get("offline_password_hash") or "")
        if not encoded:
            raise ValueError("许可证版本过旧，请联网重新下载许可证")
        if (
            str(payload.get("username", "")).casefold() != username.strip().casefold()
            or not verify_offline_password(password, encoded)
        ):
            raise ValueError("请检查账号和密码是否输入正确")
        return CloudAuthSession(
            username=payload["username"],
            display_name=payload.get("display_name", ""),
            role=payload["role"],
            machine_id=self.keys.machine_id,
            authorization_end_utc=payload["expires_at"],
            login_mode="OFFLINE",
        )
