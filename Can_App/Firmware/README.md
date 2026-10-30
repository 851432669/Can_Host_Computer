# App 分层、三灯与模块诊断

App固定链接/运行于Primary 0x08008000，容量0xB000（44KB）。
Secondary只供Boot下载、交换和回退，不是第二个链接地址。

## 分层

- Contracts：协议、版本和模块配置，不保存业务状态。
- Board：时钟、GPIO、CAN、UART环形缓冲及STATUS ADC。
- Drivers：EC200U、LC76G、M95512的独立设备驱动。
- Services：模块调度、参数CRC双副本与显式EEPROM测试。
- Communication：CAN中断分发、发送、查询及模块诊断快照。
- Upgrade：原三秒确认、升级请求持久化和复位调度。
- Indicators：LED5/6收发合并，app_mode控制LED7。
- Runtime：main调用的初始化与非阻塞编排，不包含外设解析算法。

新增模块失败仅反映到诊断，不因无SIM/无定位/EEPROM缺件导致App回滚。
自有C/H文件不超过200行，函数中文注释说明功能及上下层关系。

## PA4与LED

PA4不再控制LED14，Boot和App均配置模拟高阻；App ADC1通道4读取EC200U STATUS。
原板LED14/Q8负载仍存在，ADC门限和估算电压须实测，不代表电平转换已经完成。

LED5/PA8、LED6/PA5保留CAN发送/接收亮100ms、至少500ms间隔，查询静默。
LED7/PA9：Boot等待每500ms亮100ms，选定升级每200ms亮100ms，交换/回滚常亮。

| Keil Target | App LED7 | HEX |
| --- | --- | --- |
| CAN_App_Primary | 常亮 | MDK-ARM/CAN/Primary/CAN_App_Primary.hex |
| CAN_App_Primary_Blink | 亮500ms/灭500ms | MDK-ARM/CAN/Primary_Blink/CAN_App_Primary_Blink.hex |

配置入口Core/Inc/app_config.h的APP_LED7_MODE；闪烁Target Define为APP_LED7_MODE=1。
原APP_LED14_MODE和app_led14文件不再使用。
版本仍只手动维护Core/Inc/app_version_config.h，两个Target共用，不自动递增。

## 模块诊断

Local/Cloud均在独立“设备诊断”页查询EC200U、LC76G、EEPROM。
模块UART默认115200；STATUS参考电压及试验门限在Contracts/app_module_config.h。
EEPROM默认只读；显式写验仅覆盖最后128字节，需用户确认。
USART3只接收，PB10高阻，PA7开漏释放复位，不自动修改定位模块配置。
不包含4G连接业务服务器、短信或远程OTA。

EC200U电源恢复独立在Drivers/Ec200u/ec200u_power.c/.h，AT解析及GPIO映射仍由ec200u.c负责。
支持MCU由ST-Link维持运行、模块12V主供电断开再恢复的重试路径，不再只允许首次开机。
STATUS低去抖2秒且连续AT超时才触发2.2秒开机脉冲；间隔至少30秒，每轮3次后冷却120秒。
本板未提供独立VBAT有效检测，软件不能确认12V是否恢复，冷却期间需等待；不能替代供电安全检查。

**首次更换后，旧备份App可能仍输出PA4。确保两个槽位都更新为新实现后，再做回滚测试。**

详细引脚、安全边界、协议、EEPROM保留区、功能限制及验收清单见：
[设备诊断与PA4改造说明](../../docs/设备诊断与PA4改造说明.md)。

## 编译和测试

Keil工程使用相对路径和工具链变量，不需Python生成版本；编译需Arm Compiler 6。
根目录运行：

```powershell
python -m unittest discover -s Can_Boot/tests -v
```

test_ec200u_power.py使用LLVM clang将真实C时序模块编译为宿主动态库，测试二次上电、去抖、
重试冷却、最小脉冲间隔与计数回绕；未安装clang时明确跳过，不以Python模型冒充C执行结果。

升级加密、断点、交换、CONFIRM和现有CAN时序保持不变。
构建、模型测试和Virtual CAN不能替代真机电气、联网、定位和断电验证。
