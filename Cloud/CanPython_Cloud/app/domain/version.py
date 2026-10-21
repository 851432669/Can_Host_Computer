"""App 数值版本码与“型号_主版本号_次版本号”文字的转换。"""


def format_version_code(value: int) -> str:
    """由状态查询及审计层调用，解码 32 位版本字段，不补前导零。"""
    if type(value) is not int or not 1 <= value <= 0xFFFFFFFF:
        return "未知"
    model = value // 1_000_000
    major = (value // 1_000) % 1_000
    minor = value % 1_000
    return f"{model}_{major}_{minor}"
