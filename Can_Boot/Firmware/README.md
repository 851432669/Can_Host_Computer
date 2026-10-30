# Bootloader 分层接口

本次为结构重构，不修改 CAN ID/命令/状态码、Flash 布局、密钥、认证格式、续传边界和启动策略。公开加密/Swap 接口仍保留在 `Core/Inc/boot_crypto.h`、`boot_swap.h`，方便既有工程调用。

本轮最终 Keil 构建：ROM 15,992 字节（约 15.62 KB），可执行区 31,744 字节（31 KB），剩余 15,752 字节（约 15.38 KB）。重构前 ROM 为 22,564 字节（约 22.04 KB），剩余 9,180 字节（约 8.96 KB）。功能拆分改变了编译器内联边界，因此以最终 map 的真实 ROM 为准，不按源文件行数估算。

## 目录及职责

| 目录 | 职责 | 主要入口 |
| --- | --- | --- |
| Contracts | 协议常量、显式会话上下文、Swap 存储格式 | `boot_types.h`、`boot_swap_layout.h` |
| Runtime | 初始化、恢复与非阻塞主循环 | `BootRuntimeStart`、`BootRuntimeTick` |
| Protocol | 命令格式检查与分发；每种升级职责单独实现 | `ProcessFrame`，各 `Handle*` 接口 |
| Communication | CAN 应答、ISR 单邮箱交接、完成回调 | `SendResponse`、`BootCanTakeFrame` |
| Download | 目标写入及 1 KB Chunk 续传身份/进度 | `ProgramData`、`SaveResumeProgress`、`RestoreResumeState` |
| Image | 向量表、版本、硬件信息及生命周期编排 | `PrimaryLinkedImageIsValid`、`CompleteForwardSwap`、`CompleteRevertSwap` |
| Swap | 状态压缩、首次迁移、逐页复制、进度日志及三步交换 | `BootSwapRun`、`BootSwapAppendState` |
| Security | CRC/HMAC 镜像认证、AES128、SHA256/HMAC 算法 | `ImageHmacIsValid`、`BootAes128Ctr` |
| Storage | Flash 基础操作、升级标志、旧启动记录读取 | `ErasePage`、`SetUpgradeRequest`、`ReadActiveSlot` |
| Indicators | 模式显示与普通报文收发事件合并 | `BootIndicatorsTick` |
| Board | 唯一 CAN 句柄、硬件配置、清理跳转及故障入口 | `BootBoardCanInit`、`JumpToApp` |

## 上下层调用约定

1. CMSIS → `Core/Src/main.c` → Runtime。入口只持有一个零初始化的 `BootContext`。
2. 需要升级状态的业务接口显式接收 `BootContext *ctx`；不再通过散落的跨文件全局变量传递下载进度、密文身份和运行状态。
3. Runtime → Communication 获取 ISR 的单帧交接 → Protocol 分发 → Download/Security/Image/Swap/Storage；Board 负责硬件操作和最终跳转。
4. CAN ISR 只复制帧和更新 LED 事件；Flash 写入仍全部由主循环触发。接收机制仍是原来的单帧邮箱，未擅自改成队列。
5. LED 模块私有持有事件、发送邮箱掩码及计时器，通信层仅通过接口登记；查询 `0x04/0x05` 不触发收发灯。
6. 加密基础模块不依赖 HAL、CAN 或运行调度，其头文件只依赖算法类型。内部有限域与压缩辅助函数为私有静态函数。

每个自定义 Firmware C/H 文件不超过 200 行。函数中文注释写明实际功能、上层调用者与下层接口；原厂 HAL/CMSIS 不强制拆分。Keil 的 Firmware 分组与磁盘目录一一对应。

## 保留的行为

- 普通启动保留 500 ms 恢复窗口；有升级请求时，35 秒没有有效升级报文且正式镜像有效，返回 App。
- LED7 在启动等待中每 500 ms 亮 100 ms；选定升级后每 200 ms 亮 100 ms；交换/回滚常亮。
- PA4 不再控制 LED14，配置为模拟高阻，避免向 EC200U 的 1.8V STATUS 输出电平。
- 模块驱动及诊断放在 App；Boot 不初始化4G/定位/EEPROM，不增加模块查询负载。
- CAN 每包四字节；AES128-CTR 解密后写 Flash；每个完整 1 KB Chunk 保存断点及 Chunk CRC。
- 下载完成依次检查 HMAC、整包 CRC 和 Primary 链接向量表；Secondary 半成品不可用于回退。
- Scratch 一页暂存，三步逐页交换；状态及 Page/Step 记录格式和恢复扫描边界不变。
- 新 App 试运行确认后成为正式版本；未确认复位走既有回退路径；保留一次性旧 B 迁移。
- Local/Cloud 继续使用原协议，上位机不需要因目录拆分改变服务器或数据库。

旧主文件中没有调用的 A/B 认证/追加槽位函数已从新业务实现中剔除，正在使用的旧活动槽读取和迁移逻辑仍保留。旧 `Core/Src/boot_crypto.c` 和 `boot_swap.c` 已删除，全部实现迁移至新目录，Keil 不再引用旧文件。重构前完整源码备份位于根目录 `tmp/firmware_refactor_baseline`，不参与编译；确认真机验证后可归档该备份。

## 回归验证

在 Can 根目录运行：

```powershell
python -m unittest discover -s Can_Boot/tests -v
```

测试锁定重构前 71 个算法函数和 11 种命令分支的摘要，忽略中文注释、排版和显式上下文传参；同时校验 Keil 引用、200 行限制、两个 Primary Target 的内存配置及 App 复位调度顺序。现有交换恢复模型覆盖 44 页 × 3 Step，但不替代真实 Flash 日志半写入和真机反复断电验证。
