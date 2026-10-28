"""Windows凭据保管库接口；私钥不写入应用目录或独立密钥文件。"""
import ctypes
from ctypes import wintypes
import sys


class Credential(ctypes.Structure):
    """对应Windows CREDENTIALW，Generic凭据受当前Windows用户保护。"""
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(wintypes.BYTE)), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]


def api():
    """按需加载，不在应用自检或模块导入时读取任何凭据。"""
    if sys.platform != "win32":
        raise OSError("管理员凭据保管库需要Windows")
    library = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    pointer = ctypes.POINTER(Credential)
    library.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(pointer)]
    library.CredReadW.restype = wintypes.BOOL
    library.CredWriteW.argtypes = [pointer, wintypes.DWORD]
    library.CredWriteW.restype = wintypes.BOOL
    library.CredFree.argtypes = [ctypes.c_void_p]
    library.CredFree.restype = None
    library.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    library.CredDeleteW.restype = wintypes.BOOL
    return library


def read_secret(target):
    """只在明确读取管理员凭据时返回内存副本；缺失不自动生成替代密钥。"""
    library = api()
    credential = ctypes.POINTER(Credential)()
    if not library.CredReadW(target, 1, 0, ctypes.byref(credential)):
        code = ctypes.get_last_error()
        if code == 1168:
            return None
        raise OSError(code, "Windows管理员凭据无法读取")
    try:
        size = credential.contents.CredentialBlobSize
        if not 1 <= size <= 2560:
            raise ValueError("管理员凭据长度无效")
        return ctypes.string_at(credential.contents.CredentialBlob, size)
    finally:
        library.CredFree(credential)


def store_secret(target, secret):
    """仅受控初始化程序调用；不覆盖不同凭据，不输出密钥内容。"""
    if not isinstance(secret, bytes) or not 1 <= len(secret) <= 2560:
        raise ValueError("管理员凭据长度无效")
    previous = read_secret(target)
    if previous is not None:
        if previous != secret:
            raise ValueError("已有不同管理员凭据，未覆盖")
        return False
    buffer = ctypes.create_string_buffer(secret, len(secret))
    credential = Credential()
    credential.Type, credential.Persist = 1, 2
    credential.TargetName = target
    credential.Comment = "CAN管理员受保护凭据"
    credential.UserName = "CAN administrator"
    credential.CredentialBlobSize = len(secret)
    credential.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(wintypes.BYTE))
    try:
        if not api().CredWriteW(ctypes.byref(credential), 0):
            raise OSError(ctypes.get_last_error(), "Windows管理员凭据无法保存")
    finally:
        ctypes.memset(buffer, 0, len(secret))
    return True


def remove_test_secret(target):
    """仅供临时测试清理，禁止此接口删除正式管理员凭据。"""
    if not target.startswith("CanHostComputer/Test/"):
        raise ValueError("只能清理测试凭据")
    if not api().CredDeleteW(target, 1, 0) and ctypes.get_last_error() != 1168:
        raise OSError(ctypes.get_last_error(), "临时测试凭据无法清理")
