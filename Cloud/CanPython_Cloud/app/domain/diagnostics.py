"""设备诊断协议与中文展示：纯数据层，不依赖 Qt、CAN 驱动或云服务器。"""
from datetime import datetime, timedelta, timezone
import struct

CMD_DIAGNOSTIC = 0x06
CMD_DIAGNOSTIC_ACTION = 0x07
INVALID = 0xFFFFFFFF
GROUP_FIELDS = {
    "ec200u": (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 25, 38),
    "gnss": tuple(range(16, 25)) + (26,),
    "eeprom": tuple(range(32, 38)),
}
GROUP_TITLES = {"ec200u": "EC200U · 4G通信", "gnss": "LC76G · 卫星定位",
                "eeprom": "M95512 · EEPROM"}
ROW_NAMES = {
    "ec200u": ("STATUS电压", "STATUS判断", "AT通信", "IMEI", "SIM卡",
               "信号强度", "网络注册", "分组附着", "最后AT应答距今", "AT超时累计", "串口错误累计"),
    "gnss": ("模块通信", "定位状态", "纬度", "经度", "卫星数", "速度",
             "北京时间", "最后有效报文距今", "校验失败累计", "串口错误累计"),
    "eeprom": ("读取状态", "容量", "参数记录", "参数代次", "保留区写验", "错误累计"),
}


def signed(value: int) -> int:
    """将 CAN 无符号字恢复为有符号坐标，供格式化函数使用。"""
    return value - (1 << 32) if value & 0x80000000 else value


def age(value: int) -> str:
    """统一显示未收到过数据与实际数据年龄，避免把无数据显示为零秒。"""
    return "未收到" if value == INVALID else f"{value} 秒"


def rows_for(group: str, values: dict[int, int]) -> list[tuple[str, str]]:
    """把单次锁存快照转换为页面字段；无效/过期定位不展示旧坐标为当前值。"""
    v = lambda part: values.get(part, INVALID)
    if group == "ec200u":
        imei = b"".join(struct.pack("<I", v(p)) for p in range(9, 13))
        imei_text = imei.split(b"\0", 1)[0].decode("ascii", errors="ignore")
        rssi = v(6)
        signal = f"{rssi}（约 {-113 + 2*rssi} dBm）" if 0 <= rssi <= 31 else "未知"
        data = (
            "--" if v(2) == INVALID else f"{v(2)/1000:.3f} V（估算，需实测验证；ADC={v(38)}）",
            {0: "未知/门限区间", 1: "低电平（不能据此确认关机）",
             2: "高电平（试验门限）"}.get(v(3), "未知"),
            "正常" if v(4) == 1 else "无近期应答",
            imei_text if len(imei_text) == 15 and imei_text.isdigit() else "未知",
            {0: "未知", 1: "已就绪", 2: "需要PIN", 3: "其他SIM状态"}.get(v(5), "未知"),
            signal,
            {0: "未注册", 1: "已注册（本地）", 2: "正在搜索", 3: "注册被拒绝",
             4: "未知", 5: "已注册（漫游）"}.get(v(7), "未知"),
            {0: "未附着", 1: "已附着"}.get(v(8), "未知"),
            age(v(14)), str(v(13)), str(v(25)),
        )
    elif group == "gnss":
        valid = v(16) == 1 and v(17) == 1
        clock = "--"
        if v(16) == 1 and v(22) not in (0, INVALID):
            try:
                clock = datetime.fromtimestamp(
                    v(22), timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, OverflowError, OSError):
                clock = "无效时间"
        data = (
            "有有效NMEA报文" if v(16) == 1 else "无近期有效报文",
            "定位有效" if valid else "未定位/数据过期",
            f"{signed(v(18))/1e7:.7f}°" if valid else "--",
            f"{signed(v(19))/1e7:.7f}°" if valid else "--",
            str(v(20)) if v(16) == 1 else "--",
            f"{v(21)*0.036:.2f} km/h" if valid else "--",
            clock, age(v(23)), str(v(24)), str(v(26)),
        )
    else:
        data = (
            {0: "不可用/最近写验失败", 1: "读事务完成，尚未证明写入可靠",
             2: "写入并回读验证通过"}.get(v(32), "未知"),
            f"{v(33)//1024} KB" if v(33) != INVALID else "--",
            "有效（CRC通过）" if v(34) == 1 else "无有效记录（空白或校验失败）",
            str(v(35)),
            {0: "未执行", 1: "进行中", 2: "通过", 3: "失败"}.get(v(36), "未知"),
            str(v(37)),
        )
    return list(zip(ROW_NAMES[group], data))

