"""一次性管理员恢复钥迁移协议：双端校验、内存临时密钥、剪贴板只传加密材料。"""
import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

REQUEST = "CAN_ADMIN_KEY_CHALLENGE_V1"
RESPONSE = "CAN_ADMIN_KEY_RESPONSE_V1"


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def decode(text, length):
    raw = base64.b64decode(text, validate=True)
    if len(raw) != length:
        raise ValueError("迁移数据长度无效")
    return raw


def public_raw(public):
    return public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def canonical(challenge):
    return json.dumps(challenge, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verification_code(challenge):
    """原电脑需手动输入接收电脑控制台显示的码，防止剪贴板公钥被替换。"""
    return hashlib.sha256(canonical(challenge)).hexdigest()[:16].upper()


def validate_challenge(challenge, expected_public, *, now=None):
    """格式、匹配恢复公钥与短时有效期一起绑定到加密附加认证数据。"""
    now = time.time() if now is None else now
    if (not isinstance(challenge, dict) or challenge.get("format") != REQUEST
            or set(challenge) != {"format", "id", "recovery_public", "receiver_public", "expires"}
            or type(challenge.get("expires")) is not int or not now < challenge["expires"] <= now + 610):
        raise ValueError("迁移请求已失效或格式无效，请在接收电脑重新发起")
    uuid.UUID(challenge["id"])
    if decode(challenge["recovery_public"], 32) != public_raw(expected_public):
        raise ValueError("迁移请求的日志公钥与原信任体系不匹配")
    decode(challenge["receiver_public"], 32)


def new_receiver(expected_public, *, timeout=300, now=None):
    """接收临时私钥只留在当前进程；退出后不能再解密剪贴板中的历史响应。"""
    if not 30 <= timeout <= 600:
        raise ValueError("迁移等待时间须为30至600秒")
    now = time.time() if now is None else now
    private = X25519PrivateKey.generate()
    challenge = {"format": REQUEST, "id": str(uuid.uuid4()),
        "recovery_public": encode(public_raw(expected_public)),
        "receiver_public": encode(public_raw(private.public_key())), "expires": int(now + timeout)}
    return private, challenge


def wrapping_key(private, peer, challenge):
    context = canonical(challenge)
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=hashlib.sha256(context).digest(),
                info=b"CAN-ADMIN-KEY-CLIPBOARD-V1").derive(private.exchange(peer))


def encrypt_existing(raw, challenge, expected_public, confirmed_code, *, now=None):
    """只封装原匹配私钥，发送端必须核对目标控制台的校验码。"""
    validate_challenge(challenge, expected_public, now=now)
    if not hmac.compare_digest(str(confirmed_code).strip().upper(), verification_code(challenge)):
        raise ValueError("校验码不一致，未迁移管理员凭据")
    original = X25519PrivateKey.from_private_bytes(raw)
    if public_raw(original.public_key()) != public_raw(expected_public):
        raise ValueError("原日志恢复私钥与内置公钥不匹配")
    ephemeral = X25519PrivateKey.generate()
    peer = X25519PublicKey.from_public_bytes(decode(challenge["receiver_public"], 32))
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(wrapping_key(ephemeral, peer, challenge)).encrypt(nonce, raw, canonical(challenge))
    return {"format": RESPONSE, "id": challenge["id"],
        "sender_public": encode(public_raw(ephemeral.public_key())),
        "nonce": encode(nonce), "ciphertext": encode(ciphertext)}


def decrypt_response(private, challenge, response, expected_public, *, now=None):
    """接收端校验完整性及原公钥；成功后调用方直接写Windows保管库。"""
    validate_challenge(challenge, expected_public, now=now)
    if (not isinstance(response, dict) or response.get("format") != RESPONSE
            or response.get("id") != challenge["id"]
            or public_raw(private.public_key()) != decode(challenge["receiver_public"], 32)):
        raise ValueError("迁移响应不属于本次接收会话")
    try:
        peer = X25519PublicKey.from_public_bytes(decode(response["sender_public"], 32))
        raw = AESGCM(wrapping_key(private, peer, challenge)).decrypt(
            decode(response["nonce"], 12), decode(response["ciphertext"], 48), canonical(challenge))
        original = X25519PrivateKey.from_private_bytes(raw)
        if public_raw(original.public_key()) != public_raw(expected_public):
            raise ValueError("公钥不匹配")
        return raw
    except Exception as exc:
        raise ValueError("迁移响应校验失败，未保存管理员凭据") from exc
