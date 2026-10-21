"""CAN 故障提示：上层 GUI 调用，底层异常和审计原文保持完整。"""
from __future__ import annotations

import re


CONNECTION_STEPS = (
    "确认 STM32 已供电、USB 适配器已插好、CAN 接线牢固，"
    "核对所选通道和 STM32 波特率；恢复连接后等待状态刷新。"
)
RESULT_STEPS = (
    "保持 STM32 供电稳定，恢复 CAN 连接后等待状态刷新，核对当前 App 版本。"
    "在确认结果前不要反复点击回滚或复位；持续无响应时再检查通道、波特率和接线。"
)

STATUS_ADVICE = {
    1: ("STM32 不支持本次操作。", "请使用与当前 Bootloader 配套的上位机和固件。"),
    2: ("STM32 当前状态暂不允许执行此操作。",
        "等待当前烧录或恢复过程结束、状态刷新后再操作；烧录前应先进入 Boot 模式。"),
    3: ("固件大小或传输数据长度不符合要求。",
        "重新选择完整的 Primary 固件；App 有效镜像不能超过 44 KB，然后重新烧录。"),
    4: ("STM32 内部存储器擦除或写入失败。",
        "检查供电是否稳定；连接恢复后重试。若反复失败，请让工程师检查 Flash 写保护及硬件。"),
    5: ("传输数据包顺序与 STM32 预期不一致。",
        "关闭其他占用该 CAN 通道的软件，恢复稳定连接后重新点击烧录，由程序检查续传位置。"),
    6: ("固件完整性校验未通过，本次升级未完成。",
        "检查 CAN 接线、供电和固件文件，重新选择完整固件再烧录。"),
    7: ("目标 App 未通过启动检查，无法运行。",
        "选择按 Primary 地址编译的完整固件重新烧录，成功后再运行 App。"),
    8: ("固件安全认证未通过，本次固件未被接受。",
        "核对所选密钥是否与 STM32 Bootloader 配套，并使用完整、可信的固件重新烧录。"),
    9: ("本次安全升级参数与 STM32 保存的任务不一致或不完整。",
        "核对固件及配套密钥，恢复稳定连接后重新开始烧录；仍失败时联系工程师检查版本兼容性。"),
}

TIMEOUT_ADVICE = {
    0x01: ("未收到运行 App 的应答，暂时无法确认是否已启动。",
           CONNECTION_STEPS + "若已显示 App 模式，无需重复点击运行。"),
    0x02: ("未收到进入升级模式的应答，无法开始烧录。",
           CONNECTION_STEPS + "确认 STM32 能被识别，再点击 App 复位到 Boot 后重新烧录。"),
    0x03: ("未收到 App 切换到 Boot 的应答，切换结果尚未确认。",
           CONNECTION_STEPS + "若已显示 Boot 模式，可继续操作；仍为 App 模式时再重试。"),
    0x10: ("未收到烧录准备结果，无法确认目标区是否已准备完成。",
           CONNECTION_STEPS + "连接稳定后重新点击烧录，让程序重新检查升级进度。"),
    0x11: ("固件传输中断，未收到当前数据包的确认。",
           CONNECTION_STEPS + "重新选择同一固件和密钥并点击烧录，由程序核对是否可以续传。"),
    0x12: ("未收到固件校验及启动结果，本次升级结果尚未确认。", RESULT_STEPS),
    0x17: ("回滚结果尚未确认：等待期间未能收到有效的完成状态。", RESULT_STEPS),
}


def _format(advice: tuple[str, str]) -> str:
    """供提示分发器组装文本；GUI 日志和弹窗使用相同的故障与处理说明。"""
    summary, action = advice
    return f"故障说明：{summary}\n处理建议：{action}"


def can_failure_message(operation: str, diagnostic: str) -> str:
    """GUI 传入操作及诊断原文；只解释已有证据，不推断掉电或自动执行恢复。"""
    if diagnostic.startswith("本次尚未开始烧录："):
        return diagnostic
    command_match = re.search(r"命令\s*0x([0-9a-f]{2})", diagnostic, re.I)
    command = int(command_match[1], 16) if command_match else None
    status_match = re.search(r"状态码\s*=\s*0x([0-9a-f]{2})", diagnostic, re.I)
    if status_match:
        status = int(status_match[1], 16)
        if status == 7 and (command == 0x17 or operation == "rollback"):
            return _format(("没有通过校验的上一版本，当前不能回滚。",
                            "先保留当前可运行的 App；成功完成一次完整升级并保留旧镜像后，才可回滚。"))
        return _format(STATUS_ADVICE.get(status, (
            "STM32 返回了当前上位机无法解释的故障。",
            "停止重复操作，保存诊断日志并联系工程师核对 Bootloader 和上位机版本。")))
    if "写入升级标志应答超时" in diagnostic:
        return _format(TIMEOUT_ADVICE[0x03])
    if "写入升级标志失败" in diagnostic:
        return _format(("App 无法保存升级请求，未能安排进入 Boot。", STATUS_ADVICE[4][1]))
    if "应答超时" in diagnostic:
        return _format(TIMEOUT_ADVICE.get(command, (
            "未收到 STM32 的有效应答，当前操作结果尚未确认。", CONNECTION_STEPS)))
    if "CONFIRM" in diagnostic or "新App未确认" in diagnostic:
        if "版本与所选固件不一致" in diagnostic:
            return _format(("当前运行的 App 版本与所选固件不一致，本次升级未确认成功。",
                            "先查看当前版本，再核对固件版本及文件；检查新 App 的启动确认逻辑后重试。"))
        return _format(("未能确认目标 App 已稳定运行，本次操作尚未确认成功。",
                        RESULT_STEPS + "若持续处于试运行或恢复旧版本，请让工程师检查 App 初始化和启动确认。"))
    lower = diagnostic.lower()
    if any(word in lower for word in ("bus error", "bus-off", "busoff", "heavy", "warning limit")):
        return _format(("CAN 总线错误较多，通信无法正常完成。",
                        CONNECTION_STEPS + "检查 CAN_H/CAN_L、共地及终端电阻，并确认总线上有正常工作的接收设备。"))
    if "queue" in lower and any(word in lower for word in ("late", "overrun", "full")):
        return _format(("CAN 接收缓存来不及处理，部分应答可能丢失。",
                        "关闭占用同一适配器的其他软件，减少无关总线报文；重连后先核对当前状态与版本。"))
    if "断点无效" in diagnostic or "序号或已写字节数不匹配" in diagnostic:
        return _format(("STM32 返回的烧录进度不一致，已停止继续写入。",
                        "核对所选固件与上次失败任务是否相同，恢复稳定连接后重试；仍失败时联系工程师检查续传记录。"))
    if any(word in diagnostic for word in ("认证失败", "安全升级参数", "安全参数分片")):
        return _format(STATUS_ADVICE[8 if "认证失败" in diagnostic else 9])
    if any(word in diagnostic for word in ("目标地址", "向量表", "版本描述符", "Primary链接", "Primary 链接")):
        return _format(("固件或 STM32 分区信息与当前升级方式不匹配。",
                        "选择 Primary Target 生成的 HEX，并确认 STM32 已安装配套的主次分区 Bootloader。"))
    if any(word in diagnostic for word in ("CAN 发送失败", "CAN 接收失败", "关闭CAN硬件失败")):
        return _format(("CAN 适配器通信或连接释放失败。",
                        CONNECTION_STEPS + "关闭占用该适配器的软件，再断开并重新连接适配器。"))
    if any(word in lower for word in ("no such file", "permission denied")) or "密钥" in diagnostic:
        return _format(("无法读取所选固件或密钥，或文件内容不符合要求。",
                        "重新选择可访问的完整 HEX 固件，确认文件未被移动且具有读取权限。"))
    if operation == "connect":
        return _format(("无法打开所选 CAN 适配器。",
                        "检查 USB 连接、适配器型号、通道和驱动安装情况，关闭占用该设备的其他软件后重连。"))
    return _format(("本次操作未能完成，现有信息不足以确定具体原因。",
                    "先核对 STM32 当前状态和连接情况；仍无法操作时，请将诊断日志提供给工程师排查。"))
