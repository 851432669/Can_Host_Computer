# STM32F103 CAN Bootloader 上位机

## 启动

```powershell
cd D:\Work\July\7.22\Can\CanPython
py -m pip install -r requirements.txt
py main.py
```

GUI首先登录本地升级服务器`http://127.0.0.1:8000`。登录Token只保存在内存，
密码在登录成功后立即从输入框清除。登录后会读取产品、STM32设备和已登记固件版本；
未登录时CAN连接和升级操作不可用。

界面分为两个步骤：

1. 选择 CAN 硬件驱动、通道和波特率，然后点击“连接”。
2. 硬件连接成功后，选择 BIN/HEX、48字节安全密钥并执行操作。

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

## A/B分区、BIN和Intel HEX

- App A：`0x08008000..0x08012FFF`；App B：`0x08013000..0x0801DFFF`。
- BIN必须由对应的A/B Keil Target生成；上位机会根据复位向量判断链接槽。
- HEX/IHX：解析 Intel HEX 的绝对地址、记录校验和及扩展地址，把地址空洞填为 `0xFF` 后烧写。
- HEX中的数据必须完整位于App A或App B范围。
- 单槽最大为45056字节，并且起始位置必须包含有效App向量表。

当前 Keil 工程生成的 `CAN.hex` 已验证可转换为与 `CAN.bin` 完全相同的字节流。

## 命令行

```powershell
py main.py flash ..\Can_App\MDK-ARM\CAN\CAN_App_B.bin --key firmware_key.hex --interface pcan --channel PCAN_USBBUS1 --bitrate 125000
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

数据包携带16位包号，每包最多4字节密文。`0x15`分片发送16字节CTR Nonce，`0x16`分片发送32字节HMAC标签。Boot解密后写非活动槽，只有HMAC-SHA256、明文CRC32和向量表全部通过才切换活动槽。

## 密钥与安全流程

- 密钥文件严格为48字节：AES-128密钥16字节，HMAC-SHA256密钥32字节；支持二进制或96位十六进制文本。
- GUI默认读取同目录的`firmware_key.hex`，也可以浏览选择其他密钥。
- HMAC认证域为：`CANFW1 || 目标地址LE32 || 长度LE32 || CRC32LE32 || Nonce || 密文`。
- 当前仓库密钥是开发密钥。量产前必须为产品更换密钥，并建议开启STM32 RDP Level 1。

## 断电保护升级标志

- 升级标志页：`0x0801E800..0x0801EBFF`；断点页：`0x0801EC00..0x0801EFFF`。
- App 收到“复位到 Boot”命令后，先写入升级标志，再复位。
- Boot 上电发现升级标志时强制留在升级模式。
- HMAC、CRC32和App向量表检查全部成功后，Boot才切换槽、擦除升级标志并跳转App。
- 升级中途断电或通信中断时，参数页不会被 App 区擦除；再次上电仍会进入 Boot 升级模式。
- 没有升级标志且 App 有效时，Boot 会先提供 8 秒 CAN 恢复窗口，超时后跳转 App。
- “不升级，运行App”会放弃非活动槽的续传记录，只跳转仍然有效的活动槽。
