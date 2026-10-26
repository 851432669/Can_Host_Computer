"""原生构建常量门禁：防止编译缓存把另一模块的常量对象链接进当前扩展。"""
import hashlib
from pathlib import Path


def verify_embedded_constants(binary, build_directory):
    """native_build 在生成 profile 前调用；比较本次生成 blob 与实际 PE 中的完整字节。

    固定 Windows/Zig 工具链使用未变形的常量区嵌入；只返回哈希，不输出密钥/业务常量。
    源码哈希或编译退出码不能代替此检查：错误缓存对象也可能链接成功。
    """
    blob = Path(build_directory) / "blobs/__constant.bin"
    expected = blob.read_bytes()
    if not expected or expected not in Path(binary).read_bytes():
        raise ValueError("原生模块常量与本次编译不一致，已停止发布，请检查编译缓存")
    return hashlib.sha256(expected).hexdigest()
