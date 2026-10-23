# CAN升级上位机代码架构

上位机采用“入口/界面/业务/基础设施/领域定义”分层。上层可以调用下层，底层
模块不能反向依赖GUI，避免新增功能继续集中到一个大文件。

```text
main.py                         程序入口与命令行参数
app/
  domain/protocol.py            CAN ID、命令、地址、状态码和公共异常
  canbus/hardware.py            不同CAN硬件的总线创建
  canbus/zlg_zcan.py            ZLG 64位ZCAN SDK适配器
  canbus/transport.py           CAN帧收发、队列、超时、重试和请求应答
  firmware_tools/codec.py       BIN/HEX、AES-CTR、HMAC、CRC和固件元数据
  services/bootloader.py        Boot/App状态、主次分区交换、确认、回滚和断点续传
  network/upgrade_server.py     登录、注册、目录和烧录记录HTTP接口
  auth/permissions.py           普通用户/管理员的功能权限策略
  auth/service.py               离线账号、申请文件和授权业务
  auth/store.py                 本地账号SQLite存储
  storage/audit.py              CAN会话、烧录耗时和历史审计SQLite存储
  gui/config.py                 GUI的硬件、通道、波特率配置
  gui/workers.py                Qt后台CAN任务
  gui/main_window.py            四页外壳与CAN操作调度
  gui/diagnostics_controller.py 诊断页与原CAN任务队列衔接
  gui/pages/diagnostics_page.py 模块诊断独立页面
  services/diagnostics.py       App模式校验、快照查询、显式EEPROM测试
  domain/diagnostics.py         协议字段和中文数据显示
  simulation/diagnostics.py     明确标注的Virtual CAN模块模型
  gui/pages/                    连接、固件烧录和用户中心页面
  gui/widgets/                  日期弹层、历史筛选和20条分页等复用控件
  gui/widgets/animated_background.py  登录页的动态背景绘制和生命周期
  gui/gradient_mesh.py           纯背景颜色采样的时间插值，不依赖CAN业务
  gui/assets/qq_background_mesh.json  背景颜色网格，源码及EXE统一打包
```

根目录下的 `app/can_host.py`、`app/firmware.py`、`app/protocol.py`、
`app/server_client.py` 和 `app/gui_pyqt.py` 是稳定的兼容入口。旧脚本可以继续
使用原导入路径；新功能应直接放到对应分层目录。

`app/legacy_core.py` 只保留旧版名称的转发，禁止在其中继续增加实现代码。

## 与 Cloud 版的非服务器功能对齐

Local 和 Cloud 共用相同的协议、安全固件封装、CAN 厂商适配、升级服务及后台
任务逻辑。主窗口只同步 CAN 操作调度、状态轮询、分包进度、回滚权限和自动断开
后退出的行为；Local 继续使用本地签发授权和 SQLite，不导入 Cloud 的登录、
许可证、在线心跳、消息工单或记录补传模块。

`tests/test_nonserver_alignment.py` 直接解析两版源码并对比执行逻辑，不导入
Cloud 程序，也不访问服务器。`test_flash_workflow.py` 用模拟 CAN 应答检查
断点、认证失败和最终确认顺序。真实掉电时的 Flash 交换仍由 Bootloader 负责，
软件测试不等同于 STM32 真机断电验证。

管理员工具的GUI位于`../LocalAuthAdmin/main.py`，签发历史、旧数据迁移和账号唯一性
约束独立位于`../LocalAuthAdmin/issuance_store.py`，避免SQLite规则堆入窗口代码。

## 新功能放置规则

- 新增CAN厂商适配：放入 `canbus/`，并由 `hardware.py` 统一创建。
- 新增报文或协议命令：先改 `domain/protocol.py`，业务处理放入 `services/`。
- 新增固件格式或安全算法：放入 `firmware_tools/`。
- 新增窗口或对话框：放入 `gui/`，耗时任务放入独立Worker。
- 新增账号角色权限：集中放入 `auth/permissions.py`，页面只读取权限结果。
- 新增历史查询条件：存储查询写入`storage/`，筛选控件写入`gui/widgets/`。
- 恢复云端账号、License或版本管理：放入 `network/` 和相应服务模块。

## 1.1.0 工作台外壳与版本动态

- `app/gui/window_shell.py`：只组装浅色导航、公共顶栏与四页布局，不负责连接、烧录或授权。
- `app/gui/theme.py`：集中维护主题；Windows 标题栏只着色，不取消原生拖动、缩放和系统按钮。
- `app/gui/theme_icons.py`：复用 icons 图标按透明度着色；`widgets/flat_combo_box.py` 保留原 Qt 选择行为，仅绘制平面箭头。
- `app/gui/widgets/workspace_header.py`：各页共用右上角“版本动态”入口，与 Cloud 工单消息中心互不混用。
- `app/release_notes.py`：从根目录 CHANGELOG 或 EXE 内置副本读取软件发布记录，不访问网络或用户数据库。
- `app/gui/release_notes_dialog.py`：非模态历史列表与纯文本说明，打开时不阻塞 CAN 工作线程。
- 已读版本存入原界面设置的 `release_notes/local/` 或 `release_notes/cloud/`，只保存软件版本号。
- 更新日志仍以根目录 `CHANGELOG.md` 为唯一来源；修改后重新发布，不需要额外分发日志文件。

## 1.1.1 紧凑登录窗口

- `gui/login_layout.py` 与 `gui/login_style.py` 管理 320×460 布局及控件尺寸；子表单隐藏顶部标识，但不删减功能。
- `gui/widgets/login_logo.py` 每次按真实 DPI 从原始高清 PNG 生成图像，不压缩源文件，不使用 ICO 小帧放大。
- `gui/widgets/remember_password_checkbox.py` 只绘制圆形勾选框，原 `LoginMemory` 仍负责加密记忆和清除密码。
- `gui/widgets/login_window_button.py` 绘制清晰的窗口按钮；两版继续使用原登录、注册、找回密码和许可证服务。

## 登录到工作台的显示交接

- `gui/native_window_style.py` 监听自然创建的原生窗口句柄；主题初始化不强制建窗，仅在首次显示期间关闭 Windows 过渡动画，首帧后恢复。
- `gui/window_transition.py` 由 `run_gui` 的认证成功回调调用；完成样式与布局后显示主窗口，首帧绘制返回事件循环后再关闭并释放登录窗口。
- 两个模块不接触认证、密码、CAN、数据库或云端心跳；提前关闭主窗口时取消交接并保留登录页。对应测试为 `tests/test_window_transition.py`。

## 授权链路加固（待发布）

- `auth/signed_account.py`：验证密码依据与当前角色/期限依据，数据库派生字段不再单独构成授权。
- `auth/store.py`：`grant_authorization_json` 保存完整延期签名；整个导入事务失败即回滚。
- 旧注册证据一致时直接兼容；旧延期未存签名时需导入原已消费的延期文件，仅恢复证据，不改变账号和期限。原文件可从管理员签发历史恢复，不在客户端附带管理员数据库或私钥。
- `auth/operation_auth.py`：登录建立随机内存会话；后台使用独立只读连接复验授权，退出或改密后旧会话失效。
- `security/operation_policy.py` / `gui/workers.py`：打开 CAN 前检查写操作权限，未知操作及缺少认证上下文时拒绝；测试必须显式注入假服务，生产没有 Virtual CAN 绕过开关。
- `gui/authorization_exit.py`：撤销后禁止新任务，已有任务收尾后退出，避免销毁运行中的 CAN 线程。
- 本阶段不修改 Boot、固件 AES/HMAC 密钥和协议，不实施反逆向；不能声称防止客户端代码被修改、整机备份回滚或本机时间冻结。Boot 仍不识别账号授权。

