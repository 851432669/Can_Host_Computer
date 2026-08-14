"""云端在线/离线登录向 GUI 暴露的稳定数据结构。"""

from dataclasses import dataclass


@dataclass
class CloudAuthSession:
    username: str
    display_name: str
    role: str
    machine_id: str
    authorization_end_utc: str
    login_mode: str
    access_token: str | None = None
    refresh_token: str | None = None
    server_url: str = ""


@dataclass(frozen=True)
class PendingRegistration:
    application_id: str
    claim_token: str
    machine_id: str


@dataclass(frozen=True)
class PendingPasswordReset:
    application_id: str
    claim_token: str
    machine_id: str
