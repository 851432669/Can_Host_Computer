"""执行电脑的审计标识；仅用于记录来源，不作为账号授权条件。"""
import hashlib
import os
import platform
import sys
import uuid


def computer_public_id():
    """烧录审计调用：使用硬件/系统特征的摘要，避免记录 MachineGuid 原文。"""
    parts = [platform.system(), platform.machine(), platform.node(), f"{uuid.getnode():012X}"]
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\Cryptography", 0,
                    winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as key:
                parts.append(str(winreg.QueryValueEx(key, "MachineGuid")[0]))
        except OSError:
            parts.append(os.environ.get("COMPUTERNAME", "unknown"))
    return "PC-" + hashlib.sha256("|".join(parts).encode()).hexdigest().upper()[:32]
