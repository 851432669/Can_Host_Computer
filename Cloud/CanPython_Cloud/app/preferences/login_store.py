"""最近成功登录账号及可选密码密文；仅负责回填，不授予任何登录权限。"""
import base64
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from .windows_secret import protect, unprotect


@dataclass(frozen=True)
class RememberedLogin:
    """读取结果只用于输入框；记住密码不等于自动登录或绕过授权。"""
    username: str = ""
    password: str = ""
    remember_password: bool = False


class LoginPreferences:
    """由GUI注入路径和命名空间；Local、Cloud及不同服务器不能混用密码。"""

    def __init__(self, path: Path, namespace: str):
        """只保存依赖，不访问账号库；加解密均在实际保存/读取时执行。"""
        self.path = Path(path)
        self.namespace = namespace
        self.entropy = ("STM32CAN/login/v1/" + namespace).encode("utf-8")

    def _read(self) -> dict:
        """容忍首次运行、配置损坏或只读环境；不把错误内容写入日志。"""
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def load(self) -> RememberedLogin:
        """载入最近账号；密码必须通过DPAPI及账号/环境绑定检查，否则只回填账号。"""
        data = self._read()
        username = str(data.get("username") or "").strip()
        if data.get("version") != 1 or not data.get("secret"):
            return RememberedLogin(username)
        try:
            blob = base64.b64decode(data["secret"], validate=True)
            value = json.loads(unprotect(blob, self.entropy).decode("utf-8"))
            if value["username"] != username or value["namespace"] != self.namespace:
                return RememberedLogin(username)
            password = value["password"]
            if not isinstance(password, str) or not password:
                return RememberedLogin(username)
            return RememberedLogin(username, password, True)
        except (OSError, ValueError, TypeError, KeyError, UnicodeError):
            return RememberedLogin(username)

    def _write(self, data: dict) -> None:
        """原子替换偏好，避免程序退出或断电留下半个JSON；不删除账号或许可证。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False,
                prefix="login_", suffix=".tmp",
            ) as handle:
                temporary = Path(handle.name)
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()

    def save(self, username: str, password: str = "", remember: bool = False) -> str:
        """仅在成功认证后调用；加密失败仍保存账号，绝不退回明文密码。"""
        username = username.strip()
        data = {"version": 1, "username": username}
        warning = ""
        if remember and password:
            payload = json.dumps({
                "username": username, "namespace": self.namespace, "password": password,
            }, ensure_ascii=False).encode("utf-8")
            try:
                data["secret"] = base64.b64encode(protect(payload, self.entropy)).decode("ascii")
            except OSError:
                warning = "Windows加密不可用，密码未保存，请下次重新输入"
        self._write(data)
        return warning

    def forget_password(self) -> None:
        """取消勾选、切换账号或修改密码后调用；移除密文但保留最近成功账号。"""
        data = self._read()
        self._write({"version": 1, "username": str(data.get("username") or "").strip()})

