"""待领取凭证和已安装许可证的本地持久化。"""

import json
from pathlib import Path

from .models import PendingPasswordReset, PendingRegistration
from .paths import cloud_auth_data_dir, runtime_license_path


class CloudLicenseStore:
    """封装 CloudLicenseStore 相关状态与操作。"""
    def __init__(self, data_dir: Path | None = None):
        """初始化 CloudLicenseStore，保存依赖并建立默认状态。"""
        self.data_dir = data_dir or cloud_auth_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.pending_path = self.data_dir / "pending_registration.json"
        # 测试传入data_dir时保持隔离；正式运行固定保存到main.py或EXE同级。
        self.license_path = (
            self.data_dir / "offline.canlic" if data_dir is not None
            else runtime_license_path()
        )
        self.password_reset_path = self.data_dir / "pending_password_reset.json"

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

    def install(self, blob: bytes) -> Path:
        """验证许可证后将其保存到程序运行目录。"""
        try:
            self.license_path.write_bytes(blob)
        except OSError as exc:
            raise ValueError(
                f"程序目录不可写，无法保存许可证：{self.license_path}"
            ) from exc
        return self.license_path

    def read_license(self) -> bytes:
        """读取当前程序目录中的许可证文件。"""
        if not self.license_path.exists():
            raise ValueError("本机尚未安装离线许可证")
        return self.license_path.read_bytes()

    def remove_license(self) -> None:
        """云端确认中止授权后删除本机许可证，阻止后续离线登录。"""
        self.license_path.unlink(missing_ok=True)
