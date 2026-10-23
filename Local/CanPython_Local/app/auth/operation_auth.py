"""本地内存会话与后台复核；不持有密码，不跨线程使用 GUI 的 SQLite 连接。"""
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3
import uuid
from .signed_account import validated_account, credential_stamp
from ..security.operation_policy import check_role


def make_session(service, row, session_type):
    """仅在密码验证或有效的一次性导入后调用，登记随机标识，拒绝未登录构造的会话。"""
    grant = validated_account(row, service.machine_id)
    token = secrets.token_urlsafe(32)
    account_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
                               row["username"].casefold() + ":" + row["created_at_utc"]))
    session = session_type(row["username"], row["display_name"] or "", service.machine_id,
                           grant["role"], grant["authorization_end_utc"], account_id, token)
    with service._session_lock:
        service._sessions[token] = (session.username.casefold(), session.machine_id,
                                    account_id, credential_stamp(row))
    return session


def authorize_operation(service, session, operation):
    """工作线程调用；复验最新签名、期限与实际角色后才允许创建 CAN 句柄。"""
    with service._session_lock:
        expected = service._sessions.get(getattr(session, "session_token", ""))
    if (not expected or (session.username.casefold(), session.machine_id, session.account_id)
            != expected[:3] or session.machine_id != service.machine_id):
        raise ValueError("登录会话失效，请重新登录")
    uri = Path(service.store.path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM local_users WHERE username=?", (session.username,)).fetchone()
        if row is None:
            raise ValueError("账号已不存在，请重新登录")
        grant = validated_account(row, service.machine_id)
        if credential_stamp(row) != expected[3]:
            raise ValueError("账号登录凭据已更新，请重新登录")
        check_role(grant["role"], operation)
    with service._session_lock:
        if service._sessions.get(session.session_token) != expected:
            raise ValueError("登录会话已退出，请重新登录")
