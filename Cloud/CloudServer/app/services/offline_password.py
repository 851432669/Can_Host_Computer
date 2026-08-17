"""许可证专用的离线密码摘要，不复用数据库账号密码摘要字符串。"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_offline_password(password: str) -> str:
    """处理hash offline password对应的业务流程。"""
    if not password:
        raise ValueError("密码不能为空")
    return _hasher.hash(password)


def verify_offline_password(password: str, encoded: str) -> bool:
    """校验离线许可证中绑定的密码验证信息。"""
    try:
        return _hasher.verify(encoded, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
