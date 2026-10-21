"""设备状态展示：界面名称转换与协议内部的分区判断保持独立。"""


def device_status_text(text: str) -> str:
    """主窗口显示模式和成功日志时调用；保留原始状态供协议及审计使用。"""
    return (text.replace("Primary App", "App")
            .replace("App Primary", "App")
            .replace("Primary正式版本", "正式版本")
            .replace("上一版本已在Primary确认运行", "上一版本已确认运行"))
