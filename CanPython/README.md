# STM32F103 CAN Bootloader 上位机

## 使用

1. 安装 PEAK PCAN 驱动，并确保 PCAN-USB 通道未被 PCAN-View 独占。
2. 安装依赖：`py -m pip install -r requirements.txt`
3. 启动界面：`py main.py`
4. 选择 `Can_App/MDK-ARM/CAN/CAN.bin`，点击“升级并运行 App”。

默认通道为 `PCAN_USBBUS1`，波特率固定为 125 kbit/s。命令行也可使用：

```text
py main.py flash ..\Can_App\MDK-ARM\CAN\CAN.bin
py main.py jump
py main.py reset
```

`reset` 在 App 正在运行时让 MCU 复位；复位后 Bootloader 会重新等待“升级”或“运行 App”的选择。

## CAN 协议（标准帧）

| CAN ID | 方向 | 用途 |
|---|---|---|
| `0x600` | PC -> Boot | 控制命令 |
| `0x601` | PC -> Boot | 固件数据 |
| `0x580` | Boot -> PC | 8 字节应答：命令、状态、序号 LE16、值 LE32 |
| `0x602` | PC -> App | App 控制命令 |
| `0x581` | App -> PC | App 应答 |

控制命令：`01 A5` 跳转 App，`02 A5` 选择升级，`10 + size(LE16) + CRC32(LE32)` 开始，`12` 完成并校验/跳转，`13` 中止。数据帧格式为 `11 + sequence(LE16) + length + data(1..4)`。

Bootloader 会擦除 `0x08008000..0x0800FFFF`，不会擦除 `0x08000000..0x08007FFF`。固件最大 32768 字节，CRC 使用标准 CRC-32（与 Python `binascii.crc32` 相同）。
