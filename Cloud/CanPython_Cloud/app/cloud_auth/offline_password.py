"""在已解密验签的许可证内验证离线密码摘要。"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_offline_password(password: str) -> str:
    """仅供协议测试；正式摘要由服务器生成。"""
    return _hasher.hash(password)


def verify_offline_password(password: str, encoded: str) -> bool:
    """校验离线许可证中绑定的密码验证信息。"""
    try:
        return _hasher.verify(encoded, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
