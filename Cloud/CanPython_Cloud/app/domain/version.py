"""固件数值版本码与语义版本文字的转换。"""


def format_version_code(value: int) -> str:
    """将 major*1000000+minor*1000+patch 转为 major.minor.patch。"""
    if not isinstance(value, int) or value <= 0:
        return "未知"
    major = value // 1_000_000
    minor = (value // 1_000) % 1_000
    patch = value % 1_000
    return f"{major}.{minor}.{patch}"
