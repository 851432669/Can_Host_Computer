"""发行组件自检：只处理合成字节，实际执行原生 AES/HMAC 与解密，不访问账号或CAN。"""
from .firmware_keys import prepare_firmware_image, open_firmware_image
from ..domain.protocol import APP_SECONDARY_ADDRESS


def check_component_operations():
    """入口在标记成功前调用，避免只import成功却遗漏密码学后端依赖。"""
    image = bytes(range(77))
    expected = (
        bytes.fromhex("191bd46164e0c1806fc6e9037a88d17ff301f645b3b378250156d46692504d1b8e82100b42a5e033121328749f97650c9c61a226840fb324336c203c2514c02191e93930cf5aa2c2b445379c71"),
        bytes.fromhex("1d65fca4b2bc254f6307916b297b8bb9"),
        bytes.fromhex("a6ac08def5f5f8f006195135a36e9782c20edbbc591686dfc7939ab149840f2b"),
        1559985790,
    )
    try:
        packed = prepare_firmware_image(image, APP_SECONDARY_ADDRESS)
        if packed != expected:
            raise ValueError("vector")
        if open_firmware_image(packed[0], APP_SECONDARY_ADDRESS, *packed[1:]) != image:
            raise ValueError("plaintext")
    except (ValueError, TypeError, RuntimeError) as exc:
        raise RuntimeError("软件安全运算自检失败，禁止执行设备操作，请重新下载正式文件") from exc
