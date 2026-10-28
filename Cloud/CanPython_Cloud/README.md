# STM32F103 CAN Bootloader 上位机

> 新客户端支持服务器签名的账号级共享许可证（CANACC02），需配套本次服务器代码。
> 新电脑可在线领取，或导入共享许可证后用账号密码离线登录。旧CANLIC01仍校验原机器。
> 新版格式不使用机器私钥加密，按敏感账号凭据保管；日志加密方式不变。
> 详细兼容/部署说明见 [共享账号说明](../../Tools/CanAuditViewer/SHARED_ACCOUNTS.md)。


> 固件升级架构已切换为Primary/Secondary Swap：App只编译
> `CAN_App_Primary`，上位机自动写Secondary；下载断点按1 KiB Chunk提交，
> Boot交换按Page+Step恢复。旧A/B设备由Boot自动执行一次性迁移。

## 启动

```powershell
cd D:\Work\July\7.22\Can\Cloud\CanPython_Cloud
py -m pip install -r requirements.txt
py main.py
```

默认连接正式服务器 `https://cantestwisdom.abrdns.com`。

## 本地服务器测试

先启动本机 Docker 服务：

```powershell
cd D:\Work\July\7.22\Can\Cloud
docker compose up -d --build
```

再启动上位机并切换到本地服务器：

```powershell
cd D:\Work\July\7.22\Can\Cloud\CanPython_Cloud
py main.py --local-server
```

此时登录窗口显示“当前连接：本地测试服务器”，所有注册、登录、审核、许可证和
烧录补传都使用本机 `http://127.0.0.1:8080`，不会写入正式服务器数据库。本地测试
许可证、SQLite、日志、界面记忆和补传队列统一隔离在：

```text
%LOCALAPPDATA%\STM32CANUpgrade\local_test
```

需要连接局域网内的其他测试服务器时：

```powershell
py main.py --server-url http://192.168.1.20:8080
```

打包后的 EXE 也支持相同参数：

```powershell
.\CAN升级上位机.exe --local-server
```

## 云端版许可证位置

- 源码运行时，许可证保存为项目根目录下的 `offline_账号.canlic`；
- PyInstaller 打包后，许可证保存为与上位机 EXE 同级的 `offline_账号.canlic`；
- 不同账号使用独立许可证文件，不会因最近登录其他账号而互相覆盖；
- “下载许可证”和“导入许可证”都会安装到对应账号位置，成功提示框可复制路径或直接打开所在文件夹；
- 离线登录必须同时通过账号、密码、许可证签名、机器绑定和授权期限校验。

这是 Cloud 版本。程序先进入云端登录界面：注册必须联网，管理员在网页审核角色和
授权起止时间；审核通过后，用户必须先在登录页点击“查询审核并下载许可证”，再进行
在线登录。在线登录由服务器校验账号、密码和授权期限；离线登录使用绑定本机且已加密
签名的 `.canlic` 许可证。服务器不可用时不能注册或在线登录，但有效许可证仍可离线登录。

登录页的注册账号、忘记密码、下载许可证和导入许可证采用一排紧凑入口。忘记密码由
原绑定电脑在线提交，管理员网页只审核是否允许重置；批准后用户回到上位机设置新密码，
密码明文不会进入网页或许可证。

登录后的界面分为三个页面：

1. CAN连接：选择硬件驱动、通道和波特率，并按时间/硬件ID查询历史日志。
2. 固件烧录：选择BIN/HEX和48字节安全密钥，查看分包进度及操作日志。
3. 用户中心：查看当前账号、角色和授权到期时间，或退出登录。

历史日志每页固定20条，时间显示为`年-月-日 时:分:秒`。日期范围平时折叠成一行，
点击后可选择起止时间、今天、7天、本周、30天、本月或全部。成功烧录会同时在操作
日志和SQLite记录中保存耗时；失败或异常中断的耗时记为`-1`秒。

点击“烧录并运行App”时，上位机会先尝试连接Boot；如果板子正在运行App，则自动命令App写入升级标志并复位，再继续刷写，不要求手工先点“App复位到Boot”。

“连接成功”代表驱动和 CAN 通道已成功打开。执行跳转或升级命令时，上位机还会等待板子应答；若板子波特率、通道或模式不匹配，会明确提示应答超时。

## 本地优先审计与断网补传

无论在线还是离线，连接、烧录和断开记录都先按服务器和账号隔离保存：

```text
%LOCALAPPDATA%\STM32CANUpgrade\audit_v2\cloud\<账号域摘要>\audit.db
%LOCALAPPDATA%\STM32CANUpgrade\audit_v2\cloud\<账号域摘要>\traces\<任务ID>\frames.enc
```

SQLCipher加密数据库以一次CAN连接作为`connection_sessions`，并关联
`upgrade_records`和`operation_events`。数据库保存CAN硬件、通道、波特率、STM32
UID、固件文件摘要、大小、版本、结果、命令码、北京时间和密钥指纹；不保存密钥
原文。程序异常退出后，下次启动会把未闭合会话和RUNNING烧录标记为INTERRUPTED。

账号随机密钥由Windows用户级DPAPI保护；轨迹压缩后按块认证加密。
双击/右键使用日志可查看步骤、分页读取CAN帧，或直接导出CAN报文（.asc）。
失败耗时显示“失败”，中断显示“中断”。旧明文库只读兼容，不改写、不自动补传。

新烧录摘要按 `event_id` 幂等补传，详细轨迹按任务ID及块序号补传；加密队列位于：

```text
%LOCALAPPDATA%\STM32CANUpgrade\audit_v2\cloud\<账号域摘要>\outbox.db
```

后台线程每15秒尝试补传，不阻塞GUI和CAN线程。服务器用同一 `event_id` 幂等去重；
因此网络中断、程序退出和重复重试不会产生两条相同记录。离线登录期间只积累本地数据，
以后在线登录会扫描本账号新库的待同步任务并继续补传，不扫描旧共享队列。
AES/HMAC密钥原文、账号数据密钥不会上传；CAN轨迹包含本次观察到的加密升级帧。
服务器独立加密详细数据，网页提供受权限保护的诊断包导出；导出ZIP为明文。
详细说明见仓库`docs/20261020_账号隔离加密审计与ASC导出.md`。

## 代码结构

```text
main.py                         程序入口和命令行参数
app/domain/protocol.py          CAN协议、地址和公共异常
app/canbus/hardware.py          CAN硬件初始化
app/canbus/zlg_zcan.py          ZLG 64位ZCAN SDK厂商适配
app/canbus/transport.py         CAN帧收发、超时和重试
app/firmware_tools/codec.py     BIN/HEX、AES-CTR、HMAC和元数据
app/services/bootloader.py      Boot/App、A/B、断点续传和烧写业务
app/network/upgrade_server.py   可选服务器和账号接口
app/auth/                       本地账号、密码哈希、申请文件和签名校验
app/cloud_auth/                 云注册、在线登录、机器密钥和离线许可证
app/sync/                       SQLite Outbox与后台补传线程
app/auth/permissions.py         普通用户/管理员功能权限策略
app/storage/audit.py            SQLite本地审计
app/gui/login_window.py         QQ风格登录、注册和忘记密码界面
app/gui/main_window.py          三页主窗口和CAN操作调度
app/gui/pages/                  CAN连接、固件烧录、用户中心页面
app/gui/widgets/                日期弹层、历史筛选和分页控件
app/gui/workers.py              GUI后台线程
app/legacy_core.py              旧版导入兼容层，不再增加业务代码
```

## Cloud账号与机器绑定许可证

1. 注册页面联网提交账号、姓名、密码、本机ID和X25519公钥，账号在MySQL中立即占位查重。
2. 管理员网页选择普通用户/管理员并设置授权起止时间；服务器自动签发加密许可证。
3. 原电脑在登录前凭申请编号和一次性领取凭证下载许可证，领取后账号才激活。
4. 在线登录只由服务器校验；离线登录解密、验签并检查本机绑定和有效期。
5. 管理员调整角色或期限后服务器重新签发；用户下一次在线登录自动更新本地许可证。

普通用户不能使用A/B App切换，固件页不会显示“App切换”按钮；只有管理员账号显示
并可执行该功能。权限策略集中在`app/auth/permissions.py`，控制器还会做第二次校验，
避免通过脚本或误调用绕过界面限制。

账号唯一性由云端MySQL的规范化账号唯一索引保证。密码仅保存Argon2id摘要；许可证采用
临时X25519密钥交换、HKDF-SHA256、AES-256-GCM加密和Ed25519签名，服务器签名私钥只
挂载在API容器中，上位机仅包含验签公钥和当前电脑的机器私钥。

## 硬件、通道和波特率

GUI 当前保留和支持以下硬件：

- PEAK PCAN
- ZLG USBCAN-I、USBCAN-II
- ZLG USBCAN-E-U、USBCAN-2E-U
- ZLG USBCAN-4E-U

PEAK PCAN可选择`PCAN_USBBUS1..16`。ZLG通道按型号自动限制为CAN1、CAN1..2
或CAN1..4，USBCAN-8E-U暂时隐藏。ZLG使用`drivers/zlg/zlgcan_x64`中的64位
ZCAN SDK，打包时会完整收集主库、底层库和设备XML，详细要求见该目录README。

GUI以`100 kbps`、`125 kbps`、`250 kbps`、`500 kbps`、`800 kbps`、
`1000 kbps`显示常用波特率。上位机波特率必须与当前Bootloader和App固件完全
相同；当前仓库固件仍为125 kbps，只修改GUI选项不会改变STM32波特率。

## A/B分区、BIN和Intel HEX

- App A：`0x08008000..0x08012FFF`；App B：`0x08013000..0x0801DFFF`。
- BIN必须由对应的A/B Keil Target生成；上位机会根据复位向量判断链接槽。
- HEX/IHX：解析 Intel HEX 的绝对地址、记录校验和及扩展地址，把地址空洞填为 `0xFF` 后烧写。
- HEX中的数据必须完整位于App A或App B范围。
- 单槽最大为45056字节，并且起始位置必须包含有效App向量表。

当前 Keil 工程生成的 `CAN.hex` 已验证可转换为与 `CAN.bin` 完全相同的字节流。

## 启动入口限制

仅支持`py main.py`或`py main.py gui`启动登录界面。
`--local-server`、`--server-url`仍可选择GUI服务器，但不绕过登录。
旧`flash/jump/reset/rollback`命令及CAN参数已停用；设备操作和Virtual CAN测试均在登录后的GUI中执行。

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
- 开始擦除非活动槽之前，Boot会在`0x0801F400`回退状态页追加“未认证”记录；
  只有HMAC、CRC32和向量表全部通过后才追加“认证有效”。App切换同时检查该记录，
  因此半途失败但向量表看似合法的槽也不能跳转。
- 升级中途断电或通信中断时，参数页不会被 App 区擦除；再次上电仍会进入 Boot 升级模式。
- 没有升级标志且 App 有效时，Boot 会先提供 8 秒 CAN 恢复窗口，超时后跳转 App。
- “不升级，运行App”会放弃非活动槽的续传记录，只跳转仍然有效的活动槽。
# 2026-08-14 Cloud 登录界面说明

Cloud 登录页使用与 Local 相同的浅青蓝/淡紫动态背景，仅登录界面使用此效果，主窗口保持原样。配色和运动依据 QQ 登录录屏的纯背景区域拟合，是画面复现而非 QQ 原始代码。`app/gui/animated_background.py` 保留兼容入口，绘制组件位于 `app/gui/widgets/animated_background.py`，颜色插值位于 `app/gui/gradient_mesh.py`，打包数据为 `app/gui/assets/qq_background_mesh.json`。窗口隐藏、最小化或应用切到后台时暂停绘制，不需要浏览器、视频文件或 NumPy。

登录页保留在线登录、离线登录、注册账号、忘记密码、下载许可证和导入许可证。在线登录由服务器校验账号状态；离线登录必须同时校验账号、密码、机器绑定许可证和授权截止时间。所有许可证默认保存在程序（或打包后 EXE）的同级运行目录。
## 设备诊断（PA4改造）

左侧新增设备诊断：只在App模式查询EC200U、LC76G和M95512，界面仅保留刷新全部入口。
查询与烧录/交换/回滚互斥，不增加服务器接口，Local和Cloud使用相同诊断协议。
Virtual CAN可测试诊断页，明确标注模拟数据，不代表真实硬件检测。
EEPROM写验需确认，仅覆盖最后128字节；STATUS电压及门限须实测验证。
详细接线、安全限制、分层和首次更新步骤见Can根目录的
`docs/设备诊断与PA4改造说明.md`。

