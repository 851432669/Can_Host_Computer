# STM32F103 CAN Bootloader 上位机

## 启动

```powershell
cd D:\Work\July\7.22\Can\CanPython
py -m pip install -r requirements.txt
py main.py
```

程序先进入本地授权登录界面，不依赖MySQL、FastAPI或云服务器。账号注册和修改密码
采用离线申请文件与管理员Ed25519签名授权；登录成功后进入CAN升级界面。服务器代码
仅作为后续云端适配接口保留，当前不会在启动时连接。

登录后的界面分为三个页面：

1. CAN连接：选择硬件驱动、通道和波特率，并按时间/硬件ID查询历史日志。
2. 固件烧录：选择BIN/HEX和48字节安全密钥，查看分包进度及操作日志。
3. 用户中心：查看当前账号、角色和授权到期时间，或退出登录。

历史日志每页固定20条，时间显示为`年-月-日 时:分:秒`。日期范围平时折叠成一行，
点击后可选择起止时间、今天、7天、本周、30天、本月或全部。成功烧录会同时在操作
日志和SQLite记录中保存耗时；失败或异常中断的耗时记为`-1`秒。

点击“烧录并运行App”时，上位机会先尝试连接Boot；如果板子正在运行App，则自动命令App写入升级标志并复位，再继续刷写，不要求手工先点“App复位到Boot”。

“连接成功”代表驱动和 CAN 通道已成功打开。执行跳转或升级命令时，上位机还会等待板子应答；若板子波特率、通道或模式不匹配，会明确提示应答超时。

## 本地审计记录

程序不依赖MySQL或云服务器，连接、烧录和断开记录保存在：

```text
%LOCALAPPDATA%\STM32CANUpgrade\data\upgrade_history.db
%LOCALAPPDATA%\STM32CANUpgrade\logs\app.log
```

SQLite数据库以一次CAN连接作为`connection_sessions`，并关联
`upgrade_records`和`operation_events`。数据库保存CAN硬件、通道、波特率、STM32
UID、固件文件摘要、大小、版本、结果、命令码、北京时间和密钥指纹；不保存密钥
原文。程序异常退出后，下次启动会把未闭合会话和RUNNING烧录标记为INTERRUPTED。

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
app/auth/permissions.py         普通用户/管理员功能权限策略
app/storage/audit.py            SQLite本地审计
app/gui/login_window.py         QQ风格登录、注册和忘记密码界面
app/gui/main_window.py          三页主窗口和CAN操作调度
app/gui/pages/                  CAN连接、固件烧录、用户中心页面
app/gui/widgets/                日期弹层、历史筛选和分页控件
app/gui/workers.py              GUI后台线程
app/legacy_core.py              旧版导入兼容层，不再增加业务代码
```

## 本地账号与离线授权

1. 注册页面填写账号、姓名、密码和确认密码，生成`*.canreq.json`申请文件。
2. 管理员使用`..\LocalAuthAdmin\dist\CAN本地授权签发工具.exe`打开申请，选择
   普通用户/管理员及授权天数，生成`*.canauth.json`。
3. 用户回到生成申请的原电脑导入授权文件，完成注册并登录。
4. 忘记密码采用相同申请和签发流程；普通登录只校验本地账号密码及授权有效期。
5. 延长授权可在到期前或到期后申请；管理员只设置延长天数，新授权文件不再另设
   “文件可导入期限”。授权文件仍绑定原电脑、原申请并且只能使用一次。

普通用户不能使用A/B App切换，固件页不会显示“App切换”按钮；只有管理员账号显示
并可执行该功能。权限策略集中在`app/auth/permissions.py`，控制器还会做第二次校验，
避免通过脚本或误调用绕过界面限制。

客户端账号保存在`%LOCALAPPDATA%\STM32CANUpgrade\data\local_auth.db`，管理员签发
记录保存在`LocalAuthAdmin\dist\data\issued_authorizations.db`。两端都保存账号、姓名、
角色、注册/授权时间、授权天数和北京时间起止日期。密码不保存明文，只保存
PBKDF2-HMAC-SHA256派生值。授权文件绑定申请ID和电脑ID，使用Ed25519签名且只能导入一次。
管理员私钥只位于`LocalAuthAdmin\dist\keys`，绝不能复制到CAN升级上位机目录或发给用户。
签发工具通过独立的`LocalAuthAdmin/issuance_store.py`维护不区分大小写的账号唯一索引；
同一签发数据库已经登记的账号不能在另一台PC重复注册。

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
- 开始擦除非活动槽之前，Boot会在`0x0801F400`回退状态页追加“未认证”记录；
  只有HMAC、CRC32和向量表全部通过后才追加“认证有效”。App切换同时检查该记录，
  因此半途失败但向量表看似合法的槽也不能跳转。
- 升级中途断电或通信中断时，参数页不会被 App 区擦除；再次上电仍会进入 Boot 升级模式。
- 没有升级标志且 App 有效时，Boot 会先提供 8 秒 CAN 恢复窗口，超时后跳转 App。
- “不升级，运行App”会放弃非活动槽的续传记录，只跳转仍然有效的活动槽。
