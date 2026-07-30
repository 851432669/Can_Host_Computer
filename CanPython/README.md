# STM32F103 CAN Bootloader 上位机

## 启动

```powershell
cd D:\Work\July\7.22\Can\CanPython
py -m pip install -r requirements.txt
py main.py
```

界面分为两个步骤：

1. 选择 CAN 硬件驱动、通道和波特率，然后点击“连接”。
2. 硬件连接成功后，固件烧写区域才会启用。选择 BIN/HEX 固件并执行操作。

点击“升级并运行 App”时，上位机会先尝试连接 Boot；如果板子正在运行 App，则自动命令 App 写入升级标志并复位，再继续刷写，不要求手工先点“App 复位到 Boot”。

“连接成功”代表驱动和 CAN 通道已成功打开。执行跳转或升级命令时，上位机还会等待板子应答；若板子波特率、通道或模式不匹配，会明确提示应答超时。

## 硬件、通道和波特率

GUI 提供以下 `python-can` 后端：

- PEAK PCAN
- Vector
- Kvaser
- CANalyst-II
- SLCAN/CANable
- SocketCAN

通道框可以手工输入。PEAK PCAN 的 CAN1、CAN2 等通道通常对应 `PCAN_USBBUS1`、`PCAN_USBBUS2`；其他硬件应填写其驱动向 `python-can` 暴露的通道编号或名称。除了安装 `python-can`，还必须安装对应厂商的驱动/API。

可选择 100、125、250、500、800、1000 kbit/s，也可以手工填写其他波特率。上位机波特率必须与当前 Bootloader 和 App 固件的 CAN 波特率完全相同。当前仓库固件仍配置为 125 kbit/s；只把 GUI 改为 250 kbit/s，不会自动改变 STM32 的波特率。

## BIN 和 Intel HEX

- BIN：直接作为从 `0x08008000` 开始的 App 数据烧写。
- HEX/IHX：解析 Intel HEX 的绝对地址、记录校验和及扩展地址，把地址空洞填为 `0xFF` 后烧写。
- HEX 中的所有数据必须位于 `0x08008000..0x0800FBFF`。
- 固件最大为 31744 字节，并且起始位置必须包含有效 App 向量表。

当前 Keil 工程生成的 `CAN.hex` 已验证可转换为与 `CAN.bin` 完全相同的字节流。

## 命令行

```powershell
py main.py flash ..\Can_App\MDK-ARM\CAN\CAN.bin --interface pcan --channel PCAN_USBBUS1 --bitrate 125000
py main.py flash ..\Can_App\MDK-ARM\CAN\CAN.hex --interface pcan --channel PCAN_USBBUS2 --bitrate 250000
py main.py jump --interface pcan --channel PCAN_USBBUS1 --bitrate 125000
py main.py reset --interface pcan --channel PCAN_USBBUS1 --bitrate 125000
```

## CAN 升级协议

| CAN ID | 方向 | 用途 |
|---|---|---|
| `0x600` | PC → Boot | 控制命令 |
| `0x601` | PC → Boot | 固件数据 |
| `0x580` | Boot → PC | 8 字节应答：命令、状态、序号 LE16、值 LE32 |
| `0x602` | PC → App | App 控制命令 |
| `0x581` | App → PC | App 应答/回传 |

Bootloader 擦除及写入范围为 `0x08008000..0x0800FBFF`，不会改写 Boot 区和 `0x0800FC00..0x0800FFFF` 参数页。完整固件使用标准 CRC-32 校验。

## 断电保护升级标志

- 参数页：`0x0800FC00..0x0800FFFF`，大小 1 KB。
- App 收到“复位到 Boot”命令后，先写入升级标志，再复位。
- Boot 上电发现升级标志时强制留在升级模式。
- 固件接收、CRC32 和 App 向量表检查全部成功后，Boot 才擦除升级标志并跳转 App。
- 升级中途断电或通信中断时，参数页不会被 App 区擦除；再次上电仍会进入 Boot 升级模式。
- 没有升级标志且 App 有效时，Boot 会先提供 8 秒 CAN 恢复窗口，超时后跳转 App。
- 只有“已请求升级但尚未擦除 App”时，才允许选择“不升级，运行 App”；一旦开始擦除或写入，Boot 会拒绝跳转半成品 App。
