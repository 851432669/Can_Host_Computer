# STM32F103 CAN Bootloader 上位机

> 新版账号申请不要求电脑ID；V2授权可在多台电脑导入，再使用同一账号密码登录。
> 旧V1 `.canauth` 也支持共享；原签名、密码、角色和期限继续校验。每次烧录记录实际执行电脑ID。
> 升级/改密/延期分发说明见 [共享账号说明](../../Tools/CanAuditViewer/SHARED_ACCOUNTS.md)。


## 启动

```powershell
cd .\Local\CanPython_Local
py -m pip install -r requirements.txt
py main.py
```

程序先进入本地授权登录界面，不依赖MySQL、FastAPI或云服务器。账号注册和修改密码
采用离线申请文件与管理员Ed25519签名授权；登录成功后进入CAN升级界面。服务器代码
仅作为后续云端适配接口保留，当前不会在启动时连接。

登录后的界面分为四个页面：

1. CAN连接：选择硬件驱动、通道和波特率，并按时间/硬件ID查询历史日志。
2. 固件烧录：选择Primary链接的HEX，使用内置安全密钥，查看断点块、CAN分包及操作日志。
3. 设备诊断：手动查询EC200U、定位和EEPROM，显式确认后可执行保留区写验。
4. 用户中心：查看当前账号、角色和授权到期时间，或退出登录。

历史日志每页固定20条，时间显示为`年-月-日 时:分:秒`。日期范围平时折叠成一行，
点击后可选择起止时间、今天、7天、本周、30天、本月或全部。成功烧录会同时在操作
日志和数据库中保存耗时；失败显示“失败”，异常中断显示“中断”，新摘要耗时为NULL。

点击“烧录并运行App”时，上位机会先尝试连接Boot；如果板子正在运行App，则自动命令App写入升级标志并复位，再继续刷写，不要求手工先点“App复位到Boot”。

“连接成功”代表驱动和 CAN 通道已成功打开。执行跳转或升级命令时，上位机还会等待板子应答；若板子波特率、通道或模式不匹配，会明确提示应答超时。

## 本地审计记录

程序不依赖MySQL或云服务器。登录后按账号隔离保存新记录：

```text
%LOCALAPPDATA%\STM32CANUpgrade\audit_v2\local\<账号域摘要>\audit.db
%LOCALAPPDATA%\STM32CANUpgrade\audit_v2\local\<账号域摘要>\traces\<任务ID>\frames.enc
```

SQLCipher加密数据库以一次CAN连接作为`connection_sessions`，并关联
`upgrade_records`和`operation_events`。数据库保存CAN硬件、通道、波特率、STM32
UID、固件文件摘要、大小、版本、结果、命令码、北京时间和密钥指纹；不保存密钥
原文。程序异常退出后，下次启动会把未闭合会话和RUNNING烧录标记为INTERRUPTED。

账号随机密钥由Windows用户级DPAPI保护；CAN轨迹压缩后按块认证加密。
双击/右键使用日志可查看步骤、分页读取CAN帧，或直接导出CAN报文（.asc）。
导出ZIP是明文，应按敏感诊断资料保管。旧共享明文库只读兼容，不改写、不自动加密。
详细说明见仓库`docs/20261020_账号隔离加密审计与ASC导出.md`。

## 代码结构

```text
main.py                         程序入口和命令行参数
app/domain/protocol.py          CAN协议、地址和公共异常
app/canbus/hardware.py          CAN硬件初始化
app/canbus/zlg_zcan.py          ZLG 64位ZCAN SDK厂商适配
app/canbus/transport.py         CAN帧收发、超时和重试
app/firmware_tools/codec.py     BIN/HEX、AES-CTR、HMAC和元数据
app/services/bootloader.py      Boot/App、主次分区交换、最终确认、回滚和断点续传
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
3. 各台电脑导入同一授权文件，再使用账号密码登录。
4. 忘记密码采用相同申请和签发流程；普通登录只校验本地账号密码及授权有效期。
5. 延长授权可在到期前或到期后申请；管理员只设置延长天数，新授权文件不再另设
   “文件可导入期限”。旧canauth同样支持共享，但保留旧签名规定的可导入期限。

普通用户不能使用固件回滚，固件页不会显示“回滚上一版本”按钮；只有管理员账号显示
并可执行该功能。权限策略集中在`app/auth/permissions.py`，控制器还会做第二次校验，
避免通过脚本或误调用绕过界面限制。

客户端账号保存在`%LOCALAPPDATA%\STM32CANUpgrade\data\local_auth.db`，管理员签发
记录保存在管理员程序同目录的`issued_authorizations.db`（SQLCipher整库加密）。两端都保存账号、姓名、
角色、注册/授权时间、授权天数和北京时间起止日期。密码不保存明文，只保存
PBKDF2-HMAC-SHA256派生值。授权文件使用Ed25519签名，保留本机重复导入和新版revision回退保护。
管理员私钥自动从Windows受保护凭据加载，不在普通客户端内置、不生成或配发私钥文件。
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

## Primary/Secondary 分区、BIN和Intel HEX

- Primary：`0x08008000..0x08012FFF`；Secondary：`0x08013000..0x0801DFFF`，各44 KiB。
- 唯一的App链接地址是Primary，只编译`CAN_App_Primary`，不再分别编译A/B固件。
- 正常升级先写Secondary，HMAC、CRC及向量表校验通过后由Boot交换；新App最终在Primary运行，旧App留在Secondary。
- HEX/IHX：解析 Intel HEX 的绝对地址、记录校验和及扩展地址，把地址空洞填为 `0xFF` 后烧写。
- HEX中的数据必须完整位于Primary范围；旧B区链接的BIN/HEX会在上位机解析时被拒绝。
- 单槽最大为45056字节，并且起始位置必须包含有效App向量表。

当前 App 工程输出为`Can_App/MDK-ARM/CAN/Primary/CAN_App_Primary.bin`及同目录HEX。
下载物理地址由Boot应答决定，不等于App链接地址。旧A/B状态仍可识别，主要用于首次迁移，不能据此继续选择旧B区固件。

传输达到100%后仍需等待Boot完整校验、交换和App试运行确认；只有确认运行的版本
与所选固件描述符一致，才记录烧录成功。烧录耗时包含这些步骤。界面同时显示
1 KiB断点块进度和每包最多4字节的CAN分包进度。

管理员可执行“回滚上一版本”：先进入Boot，再把Secondary中的有效旧版交换回
Primary并等待确认。最近一次烧录失败后不允许回滚到未验证的镜像。回滚期间
应答丢失时会继续查询设备状态；交换日志及掉电恢复由Boot实现。

烧录期间不能退出登录；其他情况下退出登录会先断开CAN。如后台正在轮询或执行
短命令，则等工作线程释放硬件句柄后再返回本地登录页。

## 启动入口限制

仅支持`py main.py`或`py main.py gui`启动登录界面。
旧`flash/jump/reset/rollback`命令及CAN参数已停用，避免绕过登录与审计。
烧录、运行、复位、回滚及Virtual CAN测试均在登录后的GUI中执行。

## CAN 升级协议

| CAN ID | 方向 | 用途 |
|---|---|---|
| `0x600` | PC → Boot | 控制命令 |
| `0x601` | PC → Boot | 固件数据 |
| `0x580` | Boot → PC | 8 字节应答：命令、状态、序号 LE16、值 LE32 |
| `0x602` | PC → App | App 控制命令 |
| `0x581` | App → PC | App 应答/回传 |

数据包携带16位包号，每包最多4字节密文。`0x15`分片发送16字节CTR Nonce，`0x16`分片发送32字节HMAC标签。Boot解密后写下载区，只有HMAC-SHA256、明文CRC32和Primary链接向量表全部通过才开始交换。`0x14`查询下载断点，`0x17`请求回滚。

## 密钥与安全流程

- 密钥文件严格为48字节：AES-128密钥16字节，HMAC-SHA256密钥32字节；支持二进制或96位十六进制文本。
- GUI默认读取同目录的`firmware_key.hex`，也可以浏览选择其他密钥。
- HMAC认证域为：`CANFW1 || 目标地址LE32 || 长度LE32 || CRC32LE32 || Nonce || 密文`。
- 当前仓库密钥是开发密钥。量产前必须为产品更换密钥，并建议开启STM32 RDP Level 1。

## 断电保护升级标志

- 升级标志页：`0x0801E800..0x0801EBFF`；断点页：`0x0801EC00..0x0801EFFF`。
- App 收到“复位到 Boot”命令后，先写入升级标志，再复位。
- Boot发现升级请求后进入升级模式，35秒无升级活动且有合法可启动App时自动恢复。
- 无升级请求且App有效时，上电恢复窗口为500毫秒；正在交换或回滚时优先处理持久化状态。
- 镜像状态页位于`0x08007C00`；`0x0801F400`为Swap日志，`0x0801FC00`为1 KiB Scratch页。
- 每页按Primary→Scratch、Secondary→Primary、Scratch→Secondary交换，日志记录恢复位置。
- 新App试运行结束后写入CONFIRM；确认前复位时Boot按状态机恢复上一有效版本。
- 下载断点以1 KiB块持久化；续传还需要安全参数、固件长度和CRC等任务信息匹配，不会仅凭包号写入任意文件。
- “运行App”只运行Boot判定合法的版本；不把未通过完整校验的下载镜像当成正式版本。

## 验证与打包

Local 登录页使用浅青蓝/淡紫动态背景，配色与运动依据 QQ 登录
录屏的纯背景区域拟合。颜色网格位于 `app/gui/assets/qq_background_mesh.json`，
由 `app/gui/gradient_mesh.py` 插值，`app/gui/widgets/animated_background.py` 用
Qt 小图像平滑放大绘制，无需浏览器、视频文件或 NumPy。窗口隐藏、最小化或应用
切到后台时暂停绘制。此实现是画面复现，不是恢复出的 QQ 原始动画代码。

打包环境除`requirements.txt`外还需安装PyInstaller：`python -m pip install pyinstaller`。

```powershell
python -m unittest discover -s tests -v
.\build_local.ps1
```

请使用已安装`requirements.txt`中全部依赖的Python环境，尤其不能遗漏本地授权
所需的`cryptography`。可用`./build_local.ps1 -Python "完整路径/python.exe"`指定解释器。
脚本先测试再打包，并临时隔离第三方软件的DLL搜索路径，防止误带入同名但不兼容
的ICU或Windows运行库；执行结束后恢复原有环境变量。输出EXE位于`dist/CAN升级上位机.exe`。本地账号、签发公钥
和按账号隔离的SQLite历史不因与Cloud同步而替换，也不会自动连接服务器。
## 设备诊断（PA4改造）

左侧新增设备诊断：只在App模式查询EC200U、LC76G和M95512，界面仅保留刷新全部入口。
查询与烧录/交换/回滚互斥，不增加服务器接口，Local和Cloud使用相同诊断协议。
Virtual CAN可测试诊断页，明确标注模拟数据，不代表真实硬件检测。
EEPROM写验需确认，仅覆盖最后128字节；STATUS电压及门限须实测验证。
详细接线、安全限制、分层和首次更新步骤见Can根目录的
`docs/设备诊断与PA4改造说明.md`。

