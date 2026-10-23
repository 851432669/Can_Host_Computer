"""用户级 DPAPI 封装；偏好、审计和机器密钥用独立 entropy 隔离，不代替签名校验。"""
import ctypes
import os
from ctypes import wintypes


class _Blob(ctypes.Structure):
    """对应Windows DATA_BLOB，供底层加密接口交换字节数据。"""
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _blob(value: bytes):
    """构造结构及保活缓冲区；调用结束前两者必须同时保留。"""
    buffer = ctypes.create_string_buffer(value)
    return _Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))), buffer


def _transform(value: bytes, entropy: bytes, encrypt: bool) -> bytes:
    """调用用户级DPAPI；禁止交互提示，不启用任何用户均可解密的机器级标志。"""
    if os.name != "nt":
        raise OSError("当前平台不支持Windows密码保护")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = getattr(crypt32, "CryptProtectData" if encrypt else "CryptUnprotectData")
    function.argtypes = [
        ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob),
    ]
    function.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    source, source_buffer = _blob(value)
    extra, extra_buffer = _blob(entropy)
    output = _Blob()
    try:
        if not function(ctypes.byref(source), None, ctypes.byref(extra),
                        None, None, 1, ctypes.byref(output)):
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(output.data, output.size)
    finally:
        if output.data:
            kernel32.LocalFree(output.data)
        # 清理本次C接口缓冲；Python及输入框仍会正常持有本次认证所需的密码。
        ctypes.memset(source_buffer, 0, len(source_buffer))
        ctypes.memset(extra_buffer, 0, len(extra_buffer))


def protect(value: bytes, entropy: bytes) -> bytes:
    """各存储层调用；用当前 Windows 用户凭据加密，不保存应用自制解密密钥。"""
    return _transform(value, entropy, True)


def unprotect(value: bytes, entropy: bytes) -> bytes:
    """偏好读取层调用；密文损坏、上下文不符或用户凭据不同均交给上层安全降级。"""
    return _transform(value, entropy, False)

