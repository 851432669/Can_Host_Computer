# STM32 CAN 升级云端系统简要说明

## 前言
## 网页端和上位机已打通，在线状态下信息实现互传，网页端可实时监控上位机，管理上位机账号授权
## 网页端分为 普通页面管理员/超级页面管理员 
## 超级页面管理员拥有网页所有权限，可管理网页管理员账号授权
    ## Pro：admin 123456
    ## Normal： admin1 admin1
## 常态化下为节流 服务器为关闭状态
## 科学上网即可访问 CAN升级云端管理网址 https://cantestwisdom.abrdns.com 
## 上位机存于exe文件夹下 其余文件为源码
## 2026_08_14_V1.0 基础功能已实现 By:Zeng_Weibo


## 一、系统用途
本目录为 STM32 CAN Bootloader 系统的 Cloud 版本，主要包括：

1. 云版 CAN 升级上位机；
2. 云端账号注册、在线登录、离线许可证登录和授权管理；
3. 管理网页的注册审核、密码重置审核、账号管理和网页管理员管理；
4. CAN 固件烧录记录本地保存、联网补传和网页查询；
5. 用户问题反馈、工单回复及上位机消息中心；
6. 阿里云 ECS、Docker、MySQL、API、管理网页和 HTTPS 公网入口。

## 二、当前服务器信息

| 项目 | 当前配置 |
| --- | --- |
| 云服务商 | 阿里云 ECS |
| 服务器区域 | 中国香港 |
| 操作系统 | Ubuntu 22.04 64 位 |
| 服务器配置 | 2 vCPU、2 GiB 内存 |
| 公网 IPv4 | `47.76.120.44` |
| 服务器项目目录 | `/opt/can-cloud` |
| 公网域名 | <https://cantestwisdom.abrdns.com> |
| 健康检查 | <https://cantestwisdom.abrdns.com/api/v1/health> |

阿里云安全组需要开放 TCP 22、80、443。MySQL 的 3306 端口不得直接开放到公网。

## 三、Docker 服务

- `mysql`：保存账号、授权、登录会话、审核申请、烧录记录和工单数据。
- `api`：FastAPI 云端接口，负责认证、授权、审核、许可证、记录同步和工单业务。
- `admin-web`：网页管理端，由管理员或超级管理员使用。
- `caddy`：公网统一入口，负责 HTTP 跳转 HTTPS、TLS 证书和反向代理。

容器配置使用：

- `compose.yaml`
- `deploy/server/compose.server.yaml`

MySQL 数据保存在 Docker 命名数据卷中，不在 Cloud/MySql 文件夹内。
禁止执行“docker compose down -v”，否则可能删除数据库和证书数据卷。

## 四、主要目录

- `CanPython_Cloud`：云版 CAN 升级上位机，默认连接公网服务器。
- `CloudServer`：正式云端 API、数据库模型、业务服务和数据库迁移代码。
- `CloudAdminWeb`：云端管理网页。
- `CloudAuthAdmin`：早期授权工具代码，当前主要授权职责已转移到管理网页。
- `deploy`：本地打包、数据库迁移、服务器部署、Caddy 和部署验证脚本。
- `scripts`：环境配置、许可证密钥生成及流程验证脚本。
- `secrets`：许可证签名私钥，必须严格保管并进行离线备份。
- `backups`：服务器项目包和数据库迁移备份。
- `docs`：设计、开发和调整记录，不参与程序运行。
- `MySql`：旧版后端原型，当前正式服务已由 `CloudServer` 替代。

## 五、账号和许可证流程
1. 用户在云版上位机填写账号和密码并提交注册申请；
2. 服务器保存申请，超级管理员在管理网页中审核；
3. 审核通过时设置普通用户/管理员角色及授权期限；
4. 用户在登录前点击“下载许可证”，许可证默认保存在上位机或 EXE 同级目录；
5. 在线登录由服务器校验账号、密码、授权状态和授权截止时间；
6. 离线登录校验账号、密码、本机绑定信息、许可证签名和有效期；
7. 忘记密码需要提交服务器，由超级管理员审核后才能设置新密码；
8. 普通用户不显示 App 切换功能，管理员用户可以使用该功能。

在线登录允许同一账号在其他电脑登录；机器绑定仅用于离线许可证登录。

## 六、管理网页功能
超级管理员 admin 拥有全部管理权限，包括：

1. 上位机账号注册审核及密码重置审核；
2. 上位机账号授权期限、角色、激活、中止授权和逻辑注销；
3. 网页管理员注册审核、密码重置审核和网页账号管理；
4. 烧录记录筛选、时间范围查询、操作人查询；
5. 工单中心查询和回复。

普通网页管理员不具备超级管理员专属审核和注销权限。

## 七、云版上位机流程
云版上位机默认服务器地址：<https://cantestwisdom.abrdns.com>

服务器地址代码位置：`CanPython_Cloud/app/cloud_auth/server_config.py`

主要运行流程：

1. 用户在线或离线登录；
2. 连接 PEAK PCAN 或支持的 ZLG CAN 适配器；
3. 读取 STM32 UID、当前 Boot/App 状态、App A/B 和软件版本；
4. 选择 BIN/HEX 固件并通过 CAN 分包烧录；
5. 显示当前包数、总包数、进度和烧录耗时；
6. 烧录结果先保存到本地数据库；
7. 网络正常时上传服务器，断网时保留并在恢复联网后补传；
8. 用户可提交问题反馈，并在消息中心查看网页管理员回复。

## 八、日常更新部署

在本地 Windows PowerShell 执行：

```powershell
cd "D:\Work\July\7.22\Can"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Cloud\deploy\local\package_project.ps1"
```

将新生成的 Cloud\backups\packages\can_cloud_server_时间.zip 上传到服务器 /root/。

服务器执行：

```bash
unzip -o /root/can_cloud_server_时间.zip -d /opt/can-cloud
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml up -d --build
```

检查状态：

```bash
docker compose -f compose.yaml -f deploy/server/compose.server.yaml ps
docker compose -f compose.yaml -f deploy/server/compose.server.yaml logs --tail=100 api admin-web caddy
curl https://cantestwisdom.abrdns.com/api/v1/health
```

## 九、日常启动和停止

服务器重启后，Docker 容器会根据 restart: unless-stopped 自动恢复。

手动启动：

```bash
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml up -d
```

停止服务但保留数据库：

```bash
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml stop
```

## 十、安全注意事项
1. 不要把 .env、数据库密码、JWT 密钥或许可证私钥提交到公开仓库；
2. secrets/license_private_key.pem 必须保留，并额外进行安全离线备份；
3. 不要开放 MySQL 3306 到公网；
4. 不要执行带有 -v 的 Docker down 命令；
5. 正式更新前应备份数据库，部署后检查容器、API、网页和账号登录；
6. 公网 IP、SSH 私钥和管理员密码不得发给无关人员。

更新时间：2026-08-14（北京时间）
