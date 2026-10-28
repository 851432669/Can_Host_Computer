"""客户端内部授权状态索引；用户可见部分仍只有一个CANLIC文件。"""

from __future__ import annotations

import base64
import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .crypto import canonical_json
from .state_validation import read_signed_row, validate_state


class AuthorizationStateStore:
    """按账号隔离保存服务器签名的最高授权代数，禁止历史许可证回滚。"""

    def __init__(self, data_dir: Path, public_key: Ed25519PublicKey) -> None:
        self.path = data_dir / "authorization_state.db"
        self.public_key = public_key
        # 在线登录和心跳分别运行在后台线程，连接与锁必须允许安全跨线程使用。
        self._lock = threading.RLock()
        with self._connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS authorization_states (
                    username_normalized TEXT PRIMARY KEY,
                    machine_id TEXT NOT NULL,
                    generation INTEGER NOT NULL,
                    license_id TEXT,
                    status TEXT NOT NULL,
                    signed_envelope TEXT NOT NULL
                )
            """)

    @contextmanager
    def _connection(self):
        """每次操作使用短连接，并确保Windows立即释放数据库文件锁。"""
        db = sqlite3.connect(self.path, timeout=5.0)
        try:
            yield db
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _account(username: str) -> str:
        """账号比较不区分大小写，确保同一账号只有一条安全状态。"""
        return username.strip().casefold()

    def verify(self, envelope: dict) -> dict:
        """验证服务器Ed25519签名，拒绝客户端自行构造授权状态。"""
        try:
            if not isinstance(envelope, dict) or not isinstance(envelope.get("payload"), dict):
                raise ValueError("format")
            payload = envelope["payload"]
            signature = base64.b64decode(envelope["signature"], validate=True)
            self.public_key.verify(signature, canonical_json(payload))
            if payload.get("format") != "STM32_CAN_AUTH_STATE_V1":
                raise ValueError("format")
            return payload
        except (KeyError, TypeError, ValueError, InvalidSignature) as exc:
            raise ValueError("服务器授权状态签名无效") from exc

    def apply(self, envelope: dict, machine_id: str) -> dict:
        """只接受本机且代数不低于历史记录的服务器状态。"""
        payload = self.verify(envelope)
        if payload.get("machine_id") != machine_id and not (payload.get("authorization_scope") == "ACCOUNT" and payload.get("machine_id") == ""):
            raise ValueError("服务器授权状态不属于当前电脑")
        account = self._account(str(payload.get("username") or ""))
        validate_state(payload, account, machine_id)
        generation = payload["authorization_generation"]
        with self._lock:
            with self._connection() as db:
                old = db.execute(
                    "SELECT machine_id,generation,license_id,status,signed_envelope FROM authorization_states "
                    "WHERE username_normalized=?", (account,),
                ).fetchone()
                # 在线返回的新签名可修复被修改的派生字段，代数比较仍以旧签名为准。
                previous = read_signed_row(old, self.verify, account, machine_id, check_cache=False)
                if previous and generation < previous["authorization_generation"]:
                    raise ValueError("服务器授权状态发生回退")
                if previous and generation == previous["authorization_generation"] and (
                    payload["status"] != previous["status"]
                    or payload.get("license_id") != previous.get("license_id")
                ):
                    raise ValueError("服务器授权状态与本机记录冲突")
                db.execute(
                    """INSERT INTO authorization_states
               (username_normalized,machine_id,generation,license_id,status,signed_envelope)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(username_normalized) DO UPDATE SET
                 machine_id=excluded.machine_id,generation=excluded.generation,
                 license_id=excluded.license_id,status=excluded.status,
                 signed_envelope=excluded.signed_envelope""",
                    (account, payload["machine_id"], generation, payload.get("license_id"),
                     str(payload.get("status")), json.dumps(envelope, ensure_ascii=False)),
                )
        return payload

    def require_current(self, license_payload: dict, machine_id: str) -> None:
        """离线登录仅接受内部索引当前明确标记为ACTIVE的唯一许可证。"""
        account = self._account(str(license_payload.get("username") or ""))
        with self._lock:
            with self._connection() as db:
                row = db.execute(
                    "SELECT machine_id,generation,license_id,status,signed_envelope FROM authorization_states "
                    "WHERE username_normalized=?", (account,),
                ).fetchone()
        current = read_signed_row(row, self.verify, account, machine_id)
        if current is None:
            raise ValueError("本机授权状态缺失，请先在线登录")
        if current["status"] != "ACTIVE":
            raise ValueError("账号授权已中止")
        if (
            int(license_payload.get("authorization_generation", -1)) != current["authorization_generation"]
            or license_payload.get("license_id") != current.get("license_id")
            or (current.get("user_id") and license_payload.get("user_id") != current["user_id"])
        ):
            raise ValueError("历史许可证已失效，请使用最新许可证")

    def close(self) -> None:
        """短连接无需持有资源，保留统一生命周期接口。"""
        return None
