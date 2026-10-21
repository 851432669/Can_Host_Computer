"""为协议及界面测试生成带真实地址和行校验和的 Intel HEX 文件。"""
from pathlib import Path


def write_hex(path: Path, image: bytes, address: int = 0x08008000) -> None:
    """测试上层传入镜像字节；本夹具只编码文件，不参与生产烧录逻辑。"""
    lines = []

    def record(offset: int, kind: int, payload: bytes) -> None:
        """生成一条标准记录，并计算 Intel HEX 的二补码校验和。"""
        data = bytes((len(payload),)) + offset.to_bytes(2, "big") + bytes((kind,)) + payload
        lines.append(":" + (data + bytes((-sum(data) & 0xFF,))).hex().upper())

    current_high = None
    for offset in range(0, len(image), 16):
        absolute = address + offset
        high = absolute >> 16
        if high != current_high:
            record(0, 4, high.to_bytes(2, "big"))
            current_high = high
        record(absolute & 0xFFFF, 0, image[offset:offset + 16])
    record(0, 1, b"")
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
