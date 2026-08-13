# ZLG ZCAN SDK 文件说明

当前上位机使用`zlgcan_x64`目录中的64位ZCAN SDK：

- `zlgcan_x64/zlgcan.dll`：64位ZCAN统一接口库
- `zlgcan_x64/zlgcan.h`：接口、设备类型和结构体定义
- `zlgcan_x64/kerneldlls/`：设备底层库、配置和设备属性XML
- `【使用手册】ZLGCAN接口函数使用手册.pdf`：官方调用流程和接口说明

程序按照官方经典CAN流程调用：

1. `ZCAN_OpenDevice`打开所选型号的0号设备。
2. `ZCAN_SetValue("通道/baud_rate")`在初始化前设置波特率。
3. `ZCAN_InitCAN`以`TYPE_CAN`初始化经典CAN通道。
4. `ZCAN_StartCAN`启动通道。
5. 使用`ZCAN_Transmit`和`ZCAN_Receive`收发标准帧或扩展帧。
6. 断开时依次调用`ZCAN_ResetCAN`和`ZCAN_CloseDevice`。

当前GUI支持USBCAN-I、USBCAN-II、USBCAN-E-U、USBCAN-2E-U和
USBCAN-4E-U。USBCAN-8E-U的SDK配置虽然存在，但按项目要求暂时从GUI隐藏。

2026-08-06已使用真实USBCAN-E-U在CAN1、125 kbps下验证：设备打开、通道
初始化、协议状态查询收发和设备关闭均成功，并正确读取到STM32 App状态。

打包时必须完整保留`zlgcan_x64`目录结构，不能只复制主DLL，否则主库无法读取
`kerneldlls`中的底层库和XML配置。临时替换SDK时，可通过环境变量
`ZLG_ZCAN_DLL`指定64位`zlgcan.dll`的绝对路径。
