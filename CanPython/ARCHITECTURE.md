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
  services/bootloader.py        Boot/App状态、A/B切换、断点续传和烧写流程
  network/upgrade_server.py     登录、注册、目录和烧录记录HTTP接口
  gui/config.py                 GUI的硬件、通道、波特率配置
  gui/workers.py                Qt后台CAN任务
  gui/main_window.py            主窗口、按钮、轮询、倒计时和进度条
```

根目录下的 `app/can_host.py`、`app/firmware.py`、`app/protocol.py`、
`app/server_client.py` 和 `app/gui_pyqt.py` 是稳定的兼容入口。旧脚本可以继续
使用原导入路径；新功能应直接放到对应分层目录。

`app/legacy_core.py` 只保留旧版名称的转发，禁止在其中继续增加实现代码。

## 新功能放置规则

- 新增CAN厂商适配：放入 `canbus/`，并由 `hardware.py` 统一创建。
- 新增报文或协议命令：先改 `domain/protocol.py`，业务处理放入 `services/`。
- 新增固件格式或安全算法：放入 `firmware_tools/`。
- 新增窗口或对话框：放入 `gui/`，耗时任务放入独立Worker。
- 恢复云端账号、License或版本管理：放入 `network/` 和相应服务模块。
