"""受控迁移的Windows接口；不创建私钥文件，不记录剪贴板内容。"""
import ctypes
from ctypes import wintypes
from pathlib import Path


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def unprotect_original(path):
    """仅原Windows用户可以解开历史DPAPI文件，绝不尝试换钥。"""
    path = Path(path)
    if not path.is_file() or not 1 <= path.stat().st_size <= 16384:
        raise ValueError("原日志恢复文件无效")
    raw = path.read_bytes()
    entropy = b"CAN-AUDIT-ADMIN-PRIVATE-V1"
    source_buffer, entropy_buffer = ctypes.create_string_buffer(raw), ctypes.create_string_buffer(entropy)
    source = Blob(len(raw), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    extra = Blob(len(entropy), ctypes.cast(entropy_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL("Crypt32.dll", use_last_error=True)
    kernel = ctypes.WinDLL("Kernel32.dll", use_last_error=True)
    crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(source), None, ctypes.byref(extra), None, None, 1, ctypes.byref(output)):
        raise OSError(ctypes.get_last_error(), "须在生成原文件的Windows用户下解锁")
    try:
        if output.size != 32:
            raise ValueError("原恢复密钥长度无效")
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.memset(output.data, 0, output.size)
        kernel.LocalFree(output.data)


def clipboard_libraries():
    """显式指针签名，避免64位Windows句柄被截断。"""
    user, kernel = ctypes.WinDLL("User32.dll", use_last_error=True), ctypes.WinDLL("Kernel32.dll", use_last_error=True)
    user.OpenClipboard.argtypes, user.OpenClipboard.restype = [wintypes.HWND], wintypes.BOOL
    user.GetClipboardData.argtypes, user.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
    user.SetClipboardData.argtypes, user.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
    user.CloseClipboard.restype, user.EmptyClipboard.restype = wintypes.BOOL, wintypes.BOOL
    user.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    user.CreateWindowExW.restype = wintypes.HWND
    user.DestroyWindow.argtypes, user.DestroyWindow.restype = [wintypes.HWND], wintypes.BOOL
    kernel.GlobalAlloc.argtypes, kernel.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HANDLE
    kernel.GlobalLock.argtypes, kernel.GlobalLock.restype = [wintypes.HANDLE], ctypes.c_void_p
    kernel.GlobalUnlock.argtypes, kernel.GlobalUnlock.restype = [wintypes.HANDLE], wintypes.BOOL
    kernel.GlobalSize.argtypes, kernel.GlobalSize.restype = [wintypes.HANDLE], ctypes.c_size_t
    kernel.GlobalFree.argtypes, kernel.GlobalFree.restype = [wintypes.HANDLE], wintypes.HANDLE
    return user, kernel


def read_clipboard():
    """只接受有界文本；不会把剪贴板内容输出到控制台或日志。"""
    user, kernel = clipboard_libraries()
    if not user.OpenClipboard(None):
        return ""
    try:
        handle = user.GetClipboardData(13)
        if not handle or not 2 <= kernel.GlobalSize(handle) <= 16384:
            return ""
        pointer = kernel.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            size = kernel.GlobalSize(handle)
            return ctypes.string_at(pointer, size).decode("utf-16-le", errors="strict").split("\0", 1)[0]
        finally:
            kernel.GlobalUnlock(handle)
    finally:
        user.CloseClipboard()


def write_clipboard(text):
    """公开挑战或加密响应可以经过PowerToys同步；明文私钥从不进入剪贴板。"""
    raw = (text + "\0").encode("utf-16-le")
    if len(raw) > 16384:
        raise ValueError("迁移消息过大")
    user, kernel = clipboard_libraries()
    # 写剪贴板必须有所有者窗口；NULL所有者会使SetClipboardData失败。
    window = user.CreateWindowExW(0, "STATIC", "CAN controlled migration", 0, 0, 0, 0, 0, -3, None, None, None)
    if not window:
        raise OSError("无法创建迁移剪贴板所有者")
    if not user.OpenClipboard(window):
        user.DestroyWindow(window)
        raise OSError("剪贴板被占用，请稍后重试")
    handle = None
    try:
        handle = kernel.GlobalAlloc(0x0002, len(raw))
        if not handle:
            raise OSError("剪贴板内存分配失败")
        pointer = kernel.GlobalLock(handle)
        if not pointer:
            raise OSError("剪贴板内存锁定失败")
        ctypes.memmove(pointer, raw, len(raw))
        kernel.GlobalUnlock(handle)
        if not user.EmptyClipboard() or not user.SetClipboardData(13, handle):
            raise OSError("剪贴板写入失败")
        handle = None  # 成功后系统接管句柄。
    finally:
        if handle:
            kernel.GlobalFree(handle)
        user.CloseClipboard()
        user.DestroyWindow(window)
