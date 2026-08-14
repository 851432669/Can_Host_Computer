# CAN升级云端系统流程与Docker部署指南

## 1. 当前工程边界

本项目采用 Local 与 Cloud 两条独立产品线，避免云端开发影响已经稳定的离线版本。

```text
Local/                         已稳定，冻结，不再修改

Cloud/
├─ CanPython_Cloud/            云端版CAN升级上位机
├─ CloudAuthAdmin/             工程师云端授权签发工具
├─ MySql/                      现有FastAPI/MySQL后端基础代码
├─ CloudServer/                后续整理后的正式后端工程（待建立）
└─ CloudAdminWeb/              工程师管理与监控网页（待建立）
```

后续开发只允许修改 `Cloud/` 内的工程。Local版本只做备份和发布，不再同步Cloud功能。

---

## 2. 为什么先安装Docker

Docker用于把后端运行环境固定下来。开发电脑和云服务器都运行相同的容器，避免出现：

- 开发电脑可以运行，云服务器缺少依赖；
- Python、MySQL或系统版本不一致；
- 手工安装软件后难以恢复；
- 多次部署产生不同配置。

第一阶段计划运行以下容器：

```text
nginx          HTTPS入口和反向代理
api            FastAPI云端业务服务
mysql          MySQL 8.0数据库
admin-web      工程师管理网页
backup         数据库定时备份（后续增加）
```

Redis不是第一阶段必需组件。用户量增加或需要任务队列时再加入。

---

## 3. 当前电脑检查结果

检查日期：2026-08-11，Docker 环境已经安装并通过验证：

- Ubuntu 26.04 LTS 运行于 WSL 2；
- Docker Desktop 4.86.0，Engine 29.7.2；
- Docker Compose 5.3.1；
- Windows PowerShell 和 Ubuntu 内均可访问 Docker Engine；
- 官方 `hello-world` 容器运行成功；
- Ubuntu 与 Docker 数据存放于 `D:\WSL`，不占用主要 C 盘空间。

`Ubuntu-26.04` 在空闲时显示 `Stopped` 属于 WSL 正常的按需停止行为。

---

## 4. Windows安装Docker Desktop

### 4.1 检查CPU虚拟化

打开：

```text
任务管理器 → 性能 → CPU → 虚拟化
```

应显示“已启用”。如果显示“已禁用”，需要进入BIOS开启：

```text
Intel：Intel Virtualization Technology / VT-x
AMD：SVM Mode / AMD-V
```

### 4.2 安装WSL2

以管理员身份打开PowerShell，执行：

```powershell
wsl --install -d Ubuntu
```

执行完成后重启电脑。第一次启动Ubuntu时，系统会要求创建Linux用户名和密码。这个密码
只属于Ubuntu环境，不是Windows密码。

重启后再次以管理员身份打开PowerShell：

```powershell
wsl --update
wsl --set-default-version 2
wsl --status
wsl -l -v
```

`wsl -l -v` 中Ubuntu的VERSION应为 `2`。如果显示 `1`，执行：

```powershell
wsl --set-version Ubuntu 2
```

### 4.3 安装Docker Desktop

从Docker官网下载Windows版本：

<https://www.docker.com/products/docker-desktop/>

安装时保留以下选项：

```text
Use WSL 2 instead of Hyper-V
Add shortcut to desktop（可选）
```

安装完成后启动Docker Desktop，进入：

```text
Settings → General
```

确认开启：

```text
Use the WSL 2 based engine
Start Docker Desktop when you sign in（建议开启）
```

再进入：

```text
Settings → Resources → WSL Integration
```

开启Ubuntu集成，然后点击 `Apply & restart`。

### 4.4 验证安装

普通PowerShell执行：

```powershell
docker version
docker compose version
docker run --rm hello-world
```

三个命令都成功后，说明Docker环境可用。

### 4.5 Docker常用命令

```powershell
# 查看正在运行的容器
docker ps

# 查看全部容器
docker ps -a

# 查看镜像
docker images

# 启动当前目录的整套服务
docker compose up -d

# 查看服务状态
docker compose ps

# 实时查看日志
docker compose logs -f

# 停止服务但保留数据库卷
docker compose down

# 重新构建并启动
docker compose up -d --build
```

不要随意执行 `docker compose down -v`，其中 `-v` 会删除数据库数据卷。

---

## 5. 将来在Ubuntu云服务器安装Docker

购买Ubuntu 24.04 LTS服务器后，使用SSH登录并执行：

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu \
$(. /etc/os-release && echo \"$VERSION_CODENAME\") stable" | \
sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

退出SSH并重新登录，然后验证：

```bash
docker version
docker compose version
docker run --rm hello-world
```

云服务器安全组只开放：

```text
22     SSH，只允许工程师固定IP
80     HTTP，用于跳转HTTPS和申请证书
443    HTTPS API和管理网页
```

禁止向公网开放MySQL的 `3306` 端口。MySQL只能通过Docker内部网络被FastAPI访问。

---

## 6. 云端系统职责划分

### 6.1 CanPython_Cloud

负责：

- 用户注册、登录和Token刷新；
- 生成电脑ID和提交设备授权申请；
- 查询账号授权状态；
- CAN硬件连接和STM32信息读取；
- BIN/HEX安全烧录；
- 上传CAN会话、固件信息、烧录结果和耗时；
- 服务器断开时写入本地SQLite待同步队列；
- 网络恢复后自动补传。

不负责：

- 直接连接MySQL；
- 保存云数据库密码；
- 保存工程师签名私钥；
- 自己决定账号是否通过审批。

### 6.2 CloudAuthAdmin

负责：

- 工程师安全登录云服务器；
- 获取“网页审核通过、等待签名”的申请；
- 显示账号、电脑ID、申请类型和授权期限；
- 使用工程师电脑上的Ed25519私钥进行签名；
- 把授权票据和签名上传服务器；
- 查询自己的签发记录。

私钥必须始终留在工程师电脑，不允许上传服务器、写入网页或打入普通上位机。

### 6.3 CloudServer

负责：

- 全局账号唯一性；
- 密码摘要、登录、JWT和刷新Token；
- 账号、电脑、STM32设备和固件管理；
- 注册、改密、延期、设备绑定申请状态机；
- 校验CloudAuthAdmin上传的Ed25519签名；
- 烧录任务和烧录记录存储；
- 工程师权限、操作审计和数据查询；
- 为管理网页提供API。

### 6.4 CloudAdminWeb

网页只负责审核、管理和监控，不持有Ed25519私钥。

建议页面：

```text
登录页
系统总览
账号管理
授权申请审核
签发状态监控
电脑与STM32设备管理
固件版本管理
烧录记录查询
操作审计
```

---

## 7. 账号唯一性与多电脑规则

### 7.1 账号唯一性

服务器保存两个字段：

```text
username              用户输入和显示的账号
username_normalized   规范化并转小写后的账号
```

MySQL必须建立唯一索引：

```sql
UNIQUE KEY uk_users_username_normalized (username_normalized)
```

账号申请一提交就占用名称，不能只在审批完成后才查重，否则两个并发注册可能同时通过。

### 7.2 同一个账号在另一台电脑使用

第二台电脑不能再次注册相同账号，正确流程是：

```text
使用已有账号登录
→ 检测到新电脑ID
→ 提交“新增电脑授权”申请
→ 工程师网页审核
→ CloudAuthAdmin签名
→ 新电脑获得授权
```

是否允许一个账号绑定多台电脑，应当由产品策略配置。第一版建议普通账号最多绑定一台
电脑；换电脑需要撤销旧电脑后重新审批。

---

## 8. 工程师审核与签发流程

```text
用户提交注册/改密/延期/新电脑申请
        ↓
服务器创建 PENDING_REVIEW 申请
        ↓
工程师在管理网页审核
        ├─ 拒绝 → REJECTED
        └─ 通过 → PENDING_SIGNATURE
                         ↓
CloudAuthAdmin读取申请并在本地签名
                         ↓
服务器用公钥验签
        ├─ 失败 → SIGNATURE_INVALID
        └─ 成功 → ACTIVE / COMPLETED
```

账号状态建议：

```text
PENDING_REVIEW       等待审核
PENDING_SIGNATURE    审核通过、等待签名
ACTIVE               正常使用
EXPIRED              授权到期
DISABLED             工程师禁用
REVOKED              授权撤销
REJECTED             申请拒绝
```

授权票据至少包含：

```text
authorization_id
request_id
user_id
username_normalized
machine_id
role
permissions
issued_at
expires_at
nonce
signer_key_id
Ed25519 signature
```

---

## 9. 烧录记录上传流程

```text
CAN连接成功
→ 创建云端CAN会话
→ 读取STM32 UID、硬件版本、Boot/App版本
→ 创建升级任务UUID
→ 执行CAN烧录
→ 上传成功/失败、耗时和失败命令码
→ CAN断开时结束会话
```

每条烧录记录建议包含：

```text
操作账号及角色
电脑ID
CAN适配器、通道、波特率
STM32 UID和硬件版本
烧录前App槽和版本
目标App槽和版本
BIN/HEX名称、格式、大小和SHA256
密钥指纹key_id（禁止保存密钥原文）
开始时间、结束时间和耗时
成功/失败/中断
失败命令码、状态码和文字原因
```

### 9.1 断网补传

CAN升级不能依赖服务器始终在线。`CanPython_Cloud` 应继续使用本地SQLite作为Outbox：

```text
产生云端事件
→ 先写本地Outbox
→ HTTPS上传
→ 服务器按event_id幂等写入
→ 上传成功后标记SYNCED
→ 网络失败保持PENDING，稍后重试
```

服务器使用UUID去重，防止客户端重试产生重复烧录记录。

---

## 10. 建议数据库表

第一阶段建议：

```text
users                       用户账号和状态
machines                    用户电脑绑定
engineers                   工程师账号、角色和MFA状态
authorization_requests      注册/改密/延期/电脑绑定申请
authorizations              已签名授权票据
signing_keys                签名公钥编号和启停状态，不保存私钥
products                    产品型号
devices                     STM32 UID和硬件信息
firmwares                   固件元数据、版本和文件地址
can_sessions                CAN连接与断开会话
upgrade_jobs                一次升级任务
upgrade_records             最终烧录结果
audit_events                工程师和系统操作审计
refresh_tokens              登录刷新Token和撤销状态
```

固件文件不要直接以BLOB形式放入MySQL。第一阶段可存服务器受控目录，MySQL保存文件路径、
大小和SHA256；正式扩展时迁移到对象存储。

---

## 11. 后端和管理网页技术建议

```text
后端：       FastAPI + SQLAlchemy 2 + Alembic
数据库：     MySQL 8.0
密码：       Argon2id
登录：       短期Access Token + 可撤销Refresh Token
签名：       Ed25519
前端：       Vue 3 + TypeScript + Element Plus
部署：       Docker Compose + Nginx
测试：       pytest
```

工程师账号建议开启MFA。所有审核、签发、禁用、延期和数据导出操作必须写入审计表。

---

## 12. 推荐开发顺序

### 阶段A：本地Docker环境

1. 安装WSL2和Docker Desktop；
2. 验证 `hello-world`；
3. 整理 `Cloud/MySql` 为正式 `CloudServer`；
4. 编写API和MySQL的Dockerfile、Compose文件；
5. 本地启动并通过Swagger测试。

### 阶段B：账号和审批

1. 建立数据库迁移；
2. 实现全局账号唯一性；
3. 实现用户注册、登录和Token；
4. 实现工程师登录和RBAC；
5. 实现网页审核状态机；
6. 改造CloudAuthAdmin在线读取和上传签名。

### 阶段C：设备和烧录数据

1. 实现电脑绑定；
2. 实现STM32 UID设备登记；
3. 实现CAN会话API；
4. 实现升级任务和烧录结果API；
5. 在CanPython_Cloud加入SQLite Outbox和后台同步。

### 阶段D：管理网页

1. 系统总览；
2. 账号和授权审核；
3. 烧录记录查询；
4. 固件版本管理；
5. 操作审计和数据导出。

### 阶段E：云服务器上线

1. 购买服务器和域名；
2. 完成ICP备案；
3. 安装Docker；
4. 配置HTTPS证书；
5. 部署Compose；
6. 初始化管理员账号；
7. 恢复/验证数据库备份；
8. 小范围试运行后再正式发布。

---

## 13. 安全红线

- CanPython_Cloud和网页绝不能包含工程师私钥；
- CloudAuthAdmin私钥不能上传服务器；
- 客户端不能直接连接MySQL；
- MySQL 3306不能开放公网；
- AES/HMAC原始固件密钥不能进入日志和数据库；
- `.env`、JWT密钥和数据库密码不能提交Git；
- 所有正式API必须使用HTTPS；
- 数据库必须每天备份并定期验证恢复；
- 生产数据不能使用默认密码；
- 禁止用删除日志的方式掩盖失败或审批操作。

---

## 14. 当前云端代码进度

第一阶段基础工程已经建立：

```text
Cloud/
├─ compose.yaml                 MySQL、API、管理网页编排
├─ .env.example                非敏感配置模板
├─ scripts/generate_env.py     本机随机密钥生成工具
├─ CloudServer/                分层 FastAPI + Alembic 工程
└─ CloudAdminWeb/              独立 Nginx 管理网页
```

当前打通了账号全局唯一、Argon2id 密码、JWT/刷新会话、管理员权限、烧录记录幂等
上传和查询。最新流程取消了 CloudAuthAdmin 的正式依赖：网页管理员设置角色和授权期限，
服务器自动生成 Ed25519 签名、X25519 机器绑定、AES-256-GCM 加密的离线许可证。客户端在
登录前用一次性领取凭证下载；在线登录不依赖许可证，离线登录完全在本机解密验签。

MySQL 8.4、FastAPI 和 Nginx 管理网页已经完成首次构建并通过健康检查。服务入口为：

```text
管理网页：http://127.0.0.1:8080
Swagger：http://127.0.0.1:8080/docs
健康检查：http://127.0.0.1:8080/api/v1/health
```

后续修改代码后在 `Cloud` 目录重新构建：

```powershell
docker compose up -d --build
docker compose ps
```

## 15. 当前管理员体系与运行界面（2026-08-14）

当前正式运行链路不再依赖独立签发工具。上位机账号仍由 Cloud 上位机在线提交，网页管理员决定普通用户/设备管理员角色和授权期限；服务端生成机器绑定许可证。网页管理员账号则在管理网页登录页提交申请，只有初始 `admin` 超级管理员能够审核。

权限划分如下：

```text
SUPER_ADMIN  超级管理员：全部网页能力、网页管理员审核、逻辑注销
WEB_ADMIN    网页管理员：上位机账号授权、注册/重置审核、烧录记录查询
DEVICE_ADMIN 上位机管理员：可使用App切换
USER         普通上位机用户：隐藏App切换
```

Cloud 管理网页现已提供：

- 上位机账号关键字和授权状态筛选；
- 中止账号左滑激活，超级管理员可逻辑注销；
- 网页管理员注册和密码重置的超级管理员专属审核页；
- 烧录记录按操作人、STM32 UID、结果、北京时间范围组合查询；
- 每页20条分页；
- 所有可见时间统一为北京时间 `YYYY-MM-DD HH:mm:ss`。

账号新授权和重新激活时默认授权7天，授权时长输入与显示均为整数天。

多个网页管理员同时编辑同一账号时使用乐观锁：账号查询返回修订号，保存请求携带原修订号，数据库只允许当前修订号一致的请求更新。其他管理员先保存、中止或注销后，旧页面保存会返回409并刷新最新数据，不会发生后提交覆盖先提交。

烧录记录时间筛选提供最近1天、7天、14天和30天快捷按钮，仍可手动选择任意北京时间范围。

数据库仍统一保存 UTC。修改授权截止或时长后，前端先把北京时间显式转换为 UTC 再提交，重复保存不会产生8小时漂移。逻辑注销不会物理删除用户和历史记录，账号名也不会释放；未来如需物理清理，必须另做带备份、留存期和审计审批的离线维护任务。

本阶段数据库迁移为：

```text
0006_roles_soft_delete       角色拆分、deleted_at/deleted_by_user_id
0007_web_admin_workflows     网页管理员注册和密码重置审核表
0008_account_revision 账号授权乐观锁修订号
```

升级容器时执行：

```powershell
docker compose up -d --build api admin-web
docker compose ps
```

禁止执行 `docker compose down -v`，否则会删除 MySQL 数据卷。

下一阶段按独立模块增加电脑绑定、授权延期、改密申请、STM32 设备、固件版本和
CanPython_Cloud SQLite Outbox 同步，不修改已冻结的 Local 工程。
# 阿里云 ECS 部署

当前无域名阶段采用 SSH 隧道部署，完整的本地数据库、授权、许可证签名私钥和烧录记录迁移步骤见：

`deploy/README.md`
