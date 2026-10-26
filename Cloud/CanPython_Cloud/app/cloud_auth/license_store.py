"""待领取凭证和已安装许可证的本地持久化。"""

import json
from pathlib import Path

from .input_limits import read_license_limited
from .models import PendingPasswordReset, PendingRegistration
from .paths import cloud_auth_data_dir, license_file_name, runtime_license_path


class CloudLicenseStore:
    """封装 CloudLicenseStore 相关状态与操作。"""
    def __init__(self, data_dir: Path | None = None):
        """初始化 CloudLicenseStore，保存依赖并建立默认状态。"""
        self._isolated_data_dir = data_dir is not None
        self.data_dir = data_dir or cloud_auth_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.pending_path = self.data_dir / "pending_registration.json"
        # 旧版本只有一个固定许可证；保留路径仅用于自动迁移。
        self.license_path = (
            self.data_dir / "offline.canlic" if data_dir is not None
            else runtime_license_path()
        )
        self.password_reset_path = self.data_dir / "pending_password_reset.json"

    def license_path_for(self, username: str) -> Path:
        """返回指定账号的许可证路径，测试目录与正式运行遵循同一命名规则。"""
        if self._isolated_data_dir:
            return self.data_dir / license_file_name(username)
        return runtime_license_path(username=username)

    def save_pending(self, pending: PendingRegistration) -> None:
        """保存尚未完成的注册申请。"""
        self.pending_path.write_text(
            json.dumps(pending.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def pending(self) -> PendingRegistration | None:
        """查询并返回pending相关数据或处理结果。"""
        if not self.pending_path.exists():
            return None
        return PendingRegistration(**json.loads(self.pending_path.read_text(encoding="utf-8")))

    def clear_pending(self) -> None:
        """清除已经完成或失效的注册申请。"""
        self.pending_path.unlink(missing_ok=True)

    def save_pending_password_reset(
        self, application_id: str, claim_token: str, machine_id: str
    ) -> PendingPasswordReset:
        """保存尚未完成的密码重置申请。"""
        pending = PendingPasswordReset(application_id, claim_token, machine_id)
        self.password_reset_path.write_text(
            json.dumps(pending.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return pending

    def pending_password_reset(self) -> PendingPasswordReset | None:
        """读取本机保存的密码重置申请。"""
        if not self.password_reset_path.exists():
            return None
        return PendingPasswordReset(**json.loads(
            self.password_reset_path.read_text(encoding="utf-8")
        ))

    def clear_pending_password_reset(self) -> None:
        """清除已经完成或失效的密码重置申请。"""
        self.password_reset_path.unlink(missing_ok=True)

    def install(self, username: str, blob: bytes) -> Path:
        """将许可证保存到对应账号的独立文件，不影响其他账号。"""
        path = self.license_path_for(username)
        try:
            path.write_bytes(blob)
        except OSError as exc:
            raise ValueError(
                f"程序目录不可写，无法保存许可证：{path}"
            ) from exc
        return path

    def read_license(self, username: str, *, allow_legacy: bool = True) -> bytes:
        """读取账号许可证；升级后的首次使用可回退读取旧版单文件。

        两个入口都经有界读取，超限文件直接拒绝，不返回截断数据。
        """
        try:
            return read_license_limited(self.license_path_for(username))
        except FileNotFoundError:
            pass
        if allow_legacy:
            try:
                return read_license_limited(self.license_path)
            except FileNotFoundError:
                pass
        raise ValueError("本机尚未安装离线许可证")

    def remove_license(self, username: str) -> None:
        """只删除指定账号许可证，避免影响同一电脑上的其他账号。"""
        self.license_path_for(username).unlink(missing_ok=True)

    def remove_legacy_license(self) -> None:
        """账号许可证迁移完成后删除旧版共享许可证文件。"""
        self.license_path.unlink(missing_ok=True)
