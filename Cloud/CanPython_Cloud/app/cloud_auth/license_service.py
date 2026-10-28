"""本地许可证安装与离线登录服务。"""

import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .crypto import decrypt_license
from .account_license import MAGIC as ACCOUNT_MAGIC, decode_account_license
from .input_limits import read_license_limited
from .license_store import CloudLicenseStore
from .machine_keys import MachineKeyStore
from .models import CloudAuthSession
from .offline_password import verify_offline_password
from .authorization_state import AuthorizationStateStore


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
        self.authorization_states = AuthorizationStateStore(
            self.store.data_dir, signing_public_key
        )

    def install(self, blob: bytes) -> Path:
        """验证许可证后将其保存到程序运行目录。"""
        # 安装前完整解密验签，并从受签名保护的载荷取得账号，不能信任外部文件名。
        payload = self._decode(blob)
        username = str(payload.get("username") or "").strip()
        if not username:
            raise ValueError("许可证缺少账号信息")
        self._apply_portable_state(blob)
        return self.store.install(username, blob)

    def install_if_changed(self, blob: bytes) -> Path:
        """许可证内容发生变化时才验签并写盘，避免每次心跳重复写文件。"""
        payload = self._decode(blob)
        username = str(payload.get("username") or "").strip()
        if not username:
            raise ValueError("许可证缺少账号信息")
        try:
            if self.store.read_license(username, allow_legacy=False) == blob:
                return self.store.license_path_for(username)
        except ValueError:
            pass
        self._apply_portable_state(blob)
        return self.store.install(username, blob)

    def _decode(self, blob: bytes) -> dict:
        """执行decode内部辅助逻辑。"""
        return decrypt_license(
            blob, None if blob.startswith(ACCOUNT_MAGIC) else self.keys.private_key(), self.signing_public_key, self.keys.machine_id
        )

    def _apply_portable_state(self, blob):
        """签名文件自带初次安装依据，既有更高代数/撤销状态仍优先，禁止回退。"""
        if blob.startswith(ACCOUNT_MAGIC):
            _payload, state = decode_account_license(blob, self.signing_public_key)
            self.apply_authorization_state(state)

    def remove(self, username: str) -> None:
        """删除指定账号许可证，并兼容清理属于该账号的旧版共享文件。"""
        self.store.remove_license(username)
        if not self.store.license_path.exists():
            return
        try:
            legacy_payload = self._decode(read_license_limited(self.store.license_path))
        except ValueError:
            return
        if str(legacy_payload.get("username") or "").casefold() == username.strip().casefold():
            self.store.remove_legacy_license()

    def apply_authorization_state(self, envelope: dict) -> dict:
        """保存服务器签名状态；只更新对应账号，不删除任何许可证。"""
        return self.authorization_states.apply(envelope, self.keys.machine_id)

    def offline_login(
        self, username: str, password: str, license_path: Path | None = None
    ) -> CloudAuthSession:
        """校验账号、密码、本机标识和离线许可证。"""
        blob = (
            read_license_limited(license_path)
            if license_path else self.store.read_license(username)
        )
        payload = self._decode(blob)
        encoded = str(payload.get("offline_password_hash") or "")
        if not encoded:
            raise ValueError("许可证版本过旧，请联网重新下载许可证")
        if (
            str(payload.get("username", "")).casefold() != username.strip().casefold()
            or not verify_offline_password(password, encoded)
        ):
            raise ValueError("请检查账号和密码是否输入正确")
        self._apply_portable_state(blob)
        self.authorization_states.require_current(payload, self.keys.machine_id)
        if license_path is None:
            account_path = self.store.license_path_for(payload["username"])
            if not account_path.exists():
                # 旧版 offline.canlic 验证成功后自动迁移为账号独立文件。
                self.store.install(payload["username"], blob)
                self.store.remove_legacy_license()
        return CloudAuthSession(
            username=payload["username"],
            display_name=payload.get("display_name", ""),
            role=payload["role"],
            machine_id=self.keys.machine_id,
            authorization_end_utc=payload["expires_at"],
            login_mode="OFFLINE",
            user_id=str(payload.get("user_id") or ""),
        )

    def close(self) -> None:
        """释放内部授权状态数据库。"""
        self.authorization_states.close()
