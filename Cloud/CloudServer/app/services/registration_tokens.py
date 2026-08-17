"""登录前许可证领取凭证，只把带服务器密钥的摘要保存到数据库。"""

import hashlib
import hmac
import secrets

from app.core.config import get_settings


def _digest(raw_token: str) -> str:
    """构建或格式化digest相关数据或处理结果。"""
    return hmac.new(
        get_settings().jwt_secret.encode("utf-8"),
        raw_token.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def create_claim_token() -> tuple[str, str]:
    """创建或保存create claim token相关数据或处理结果。"""
    raw_token = secrets.token_urlsafe(48)
    return raw_token, _digest(raw_token)


def verify_claim_token(raw_token: str, stored_digest: str) -> bool:
    """校验verify claim token相关数据或处理结果。"""
    return hmac.compare_digest(_digest(raw_token), stored_digest)

