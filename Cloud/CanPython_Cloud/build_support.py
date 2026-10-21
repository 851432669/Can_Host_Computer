"""Windows运行库打包边界：只供PyInstaller使用，不参与上位机业务。"""


def prune_windows_platform_dlls(entries):
    """排除外部同名Windows ICU/API兼容桩，让受支持的Windows自行提供系统组件。

    上层：spec构建脚本；下层：Analysis条目列表。不能把其他工具的icuuc.dll
    放到EXE根目录抢先加载，否则Qt调用无版本后缀的Windows ICU导出时会失败。
    显式应用数据和ZLG目录内文件不受此规则影响。
    """
    kept = []
    for entry in entries:
        name = str(entry[0]).replace("\\", "/").lower()
        system_icu = name in {"icuuc.dll", "icuin.dll", "icudt.dll", "icudt78.dll"}
        system_shim = "/" not in name and name.startswith(("api-ms-win-", "ext-ms-win-"))
        if system_icu or system_shim:
            continue
        kept.append(entry)
    return kept

