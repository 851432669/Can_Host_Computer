"""紧凑轨迹编解码：时间偏移、ID、方向/标志和原始字节；不重复写用户名与设备信息。"""
import struct
import zlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
import secrets

FRAME = struct.Struct("<QIBBB")  # 相对微秒、CAN ID、标志、DLC、实际数据长度
MAX_RAW_BLOCK = 64 * 1024

def pack_frame(elapsed_us, identifier, data, flags=0, dlc=None):
    """传输层调用；支持经典CAN和CAN FD，拒绝损坏长度，不伪造帧。"""
    data = bytes(data)
    dlc = len(data) if dlc is None else int(dlc)
    if not 0 <= identifier <= 0x1FFFFFFF or len(data) > 64 or not 0 <= dlc <= 64 or not 0 <= flags <= 127:
        raise ValueError("CAN帧范围无效")
    return FRAME.pack(max(0, elapsed_us), identifier, flags, dlc, len(data)) + data

def frames(raw):
    """查看/导出层迭代原始块；不将全部历史记录载入内存。"""
    offset = 0
    while offset < len(raw):
        elapsed, identifier, flags, dlc, length = FRAME.unpack_from(raw, offset)
        offset += FRAME.size
        if length > 64 or dlc > 64 or flags > 127 or identifier > 0x1FFFFFFF or offset + length > len(raw):
            raise ValueError("CAN轨迹损坏")
        yield elapsed, identifier, flags, raw[offset:offset + length], dlc
        offset += length

def _block_key(key, context):
    """从账号密钥派生专用块密钥，与SQLCipher使用分域，避免跨用途直接复用。"""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=("CAN-AUDIT-BLOCK-V1:" + context).encode()).derive(key)

def seal(key, raw, context):
    """先压缩再认证加密；随机Nonce不得复用，AAD绑定任务/块序号。"""
    if len(raw) > MAX_RAW_BLOCK:
        raise ValueError("轨迹块超出限制")
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(_block_key(key, context)).encrypt(nonce, zlib.compress(raw, 3), context.encode())

def unseal(key, blob, context):
    """读取时先验证认证标签，再有界解压，拒绝压缩炸弹和跨任务替换。"""
    packed = AESGCM(_block_key(key, context)).decrypt(blob[:12], blob[12:], context.encode())
    decoder = zlib.decompressobj()
    raw = decoder.decompress(packed, MAX_RAW_BLOCK + 1)
    if len(raw) > MAX_RAW_BLOCK or not decoder.eof or decoder.unused_data:
        raise ValueError("轨迹块解压长度或格式无效")
    return raw
