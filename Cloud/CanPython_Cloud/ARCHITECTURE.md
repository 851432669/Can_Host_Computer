# CAN升级上位机代码架构

固件层采用Primary/Secondary Swap。协议常量集中在`app/domain/protocol.py`，
Primary链接校验与AES/HMAC位于`app/firmware_tools/codec.py`，CAN升级状态机位于
`app/services/bootloader.py`。GUI不得自行推断A/B地址；服务器兼容字段由
`app/storage/audit.py`生成。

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
  services/bootloader.py        Boot/App状态、A/B切换、断点续传和烧写流程
  network/upgrade_server.py     登录、注册、目录和烧录记录HTTP接口
  auth/permissions.py           普通用户/管理员的功能权限策略
  auth/service.py               离线账号、申请文件和授权业务
  auth/store.py                 本地账号SQLite存储
  storage/audit.py              CAN会话、烧录耗时和历史审计SQLite存储
  cloud_auth/                   云注册、许可证领取、在线/离线登录
  sync/outbox.py                本地优先的幂等待上传事件
  sync/worker.py                与GUI无关的单轮同步业务
  sync/qt_worker.py             不阻塞界面的Qt补传线程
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
  gui/widgets/animated_background.py  登录页动态背景的绘制与生命周期
  gui/gradient_mesh.py           与Local一致的纯背景颜色时间插值
  gui/assets/qq_background_mesh.json  背景颜色网格，源码及EXE统一打包
```

根目录下的 `app/can_host.py`、`app/firmware.py`、`app/protocol.py`、
`app/server_client.py` 和 `app/gui_pyqt.py` 是稳定的兼容入口。旧脚本可以继续
使用原导入路径；新功能应直接放到对应分层目录。

`app/legacy_core.py` 只保留旧版名称的转发，禁止在其中继续增加实现代码。

管理员工具的GUI位于`../LocalAuthAdmin/main.py`，签发历史、旧数据迁移和账号唯一性
约束独立位于`../LocalAuthAdmin/issuance_store.py`，避免SQLite规则堆入窗口代码。

## 新功能放置规则

- 新增CAN厂商适配：放入 `canbus/`，并由 `hardware.py` 统一创建。
- 新增报文或协议命令：先改 `domain/protocol.py`，业务处理放入 `services/`。
- 新增固件格式或安全算法：放入 `firmware_tools/`。
- 新增窗口或对话框：放入 `gui/`，耗时任务放入独立Worker。
- 新增账号角色权限：集中放入 `auth/permissions.py`，页面只读取权限结果。
- 新增历史查询条件：存储查询写入`storage/`，筛选控件写入`gui/widgets/`。
- 云端账号与License协议：放入 `cloud_auth/`，不得让GUI直接拼装HTTP或密码数据。
- 新增云端补传类型：放入 `sync/`，业务必须先在本地提交，再创建Outbox事件。
# 云版结构补充（2026-08-14）

- `app/cloud_auth/`：在线认证、机器许可证、服务器API和工单接口。
- `app/gui/support_dialogs.py`：问题反馈与消息中心，不包含HTTP实现。
- `app/gui/widgets/notification_button.py`：消息中心红点组件。
- 管理网页的 `js/account-row-behavior.js`：两个账号页面共用的授权日期、左滑、激活与注销行为。
- 管理网页的 `js/pages/accounts.js`：上位机业务账号页面。
- 管理网页的 `js/pages/web-admin-accounts.js`：网页管理员账号页面。
- 管理网页的 `js/pages/tickets.js`：工单查询和回复页面。

云版主程序已经解除对旧本地签发授权模块和旧兼容入口的引用；这些文件不会再进入新版EXE。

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

- `cloud_auth/state_validation.py` / `authorization_state.py`：每次离线状态读取重新验签，核对账号、机器、代数、状态和许可证 ID；在线新签名可修复派生缓存，代数比较以旧签名为准。
- `cloud_auth/operation_auth.py`：只接受认证服务登记的会话。在线写操作开始前在后台查询服务器当前身份、角色和期限；离线写操作重新验证许可证及签名状态，不联网、不自动降级。
- 在线复核超时上限为 5 秒；网络失败时尚未开始写入，用户可排查网络或明确退出后选择已有的离线登录。
- `security/operation_policy.py` / `gui/workers.py`：两版共用后台入口检查，缺少认证上下文或未知操作一律拒绝。
- `gui/authorization_exit.py`：授权中止时禁止新任务，在途 CAN 操作和审计安全完成后再退出；心跳按会话代次隔离，旧账号迟到结果不能退出新账号。
- 保留账号隔离、已有许可证、日志及所有密钥，不修改服务器、Boot、固件 AES/HMAC 协议或实施反逆向。完整旧状态备份回滚、本机时间冻结和拥有本机控制权的代码修改不属于本阶段已解决问题。

