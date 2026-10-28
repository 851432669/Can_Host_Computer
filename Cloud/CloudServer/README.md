# CAN 升级云端服务

> 共享账号扩展：新版客户端可请求账号级CANACC02许可证；连续跨机登录复用当前代数。
> 注册/改密不再要求原注册电脑ID；角色、有效期、审批、令牌及账号代数校验继续执行。
> 需同步升级客户端；当前仅源码变更，尚未部署。详见 [共享账号说明](../../Tools/CanAuditViewer/SHARED_ACCOUNTS.md)。


这是 Cloud 产品线的新后端，旧 `Cloud/MySql` 仅作为历史原型保留，新功能不再继续堆入
旧版 `api.py` 和 `models.py`。

## 分层结构

```text
app/
├─ api/                 HTTP 路由、鉴权依赖和错误响应
│  └─ routes/           按账号、用户、烧录记录等业务拆分
├─ core/                环境配置、密码/JWT、统一时区
├─ db/
│  └─ models/           每类数据一个 ORM 文件
├─ repositories/        SQL 查询与持久化
├─ schemas/             Pydantic 请求/响应结构
├─ services/            业务规则和事务边界
├─ bootstrap.py         幂等初始化组织和管理员
└─ main.py              应用装配，不编写业务逻辑
migrations/             Alembic 数据库版本迁移
scripts/                容器启动脚本
tests/                  无外部依赖的基础回归测试
```

依赖方向固定为：

```text
API → Service → Repository → ORM/数据库
```

Repository 不依赖 FastAPI，Service 不处理 HTTP，请勿从 ORM 模型直接返回密码摘要等敏感字段。

## 当前已实现

- 账号规范化和数据库唯一索引，保证忽略英文大小写后的全局账号唯一；
- Argon2id 随机盐密码摘要；
- 短期 JWT、可撤销数据库会话、刷新令牌轮换；
- ADMIN/OPERATOR 基础角色隔离；
- 注册进入 `PENDING_REVIEW`，管理员网页设置角色和授权起止日期；
- 审批通过后服务器自动签名并加密机器绑定许可证；
- 登录前凭一次性领取凭证下载许可证，私钥不会进入网页、MySQL或上位机；
- 烧录记录上传、分页筛选和管理员查询；
- `event_id` 幂等约束，支持上位机断网后的 SQLite Outbox 重试；
- 操作账号、CAN 硬件、STM32 UID、固件、耗时、失败命令和 UTC 时间追溯；
- Alembic 初始迁移、Docker 健康检查和首次管理员初始化。

注册账号不会直接激活。网页批准后账号进入 `PENDING_LICENSE_CLAIM`，只有原申请电脑
使用一次性凭证领取并保存许可证后，服务器才把账号改为 `ACTIVE`。密码只保存
Argon2id摘要，许可证只包含账号、角色、机器标识和授权日期，不包含密码。

## 账号授权流程

```text
普通用户在线注册 → PENDING_REVIEW
管理员网页设置角色和期限
服务器自动签名并加密许可证 → APPROVED / PENDING_LICENSE_CLAIM
登录界面凭一次性领取凭证下载 → CLAIMED / ACTIVE
在线登录由服务器校验；离线登录由上位机解密验签
```

CloudAuthAdmin 不再属于正式运行链路，旧目录只保留历史参考。旧在线签名 HTTP 路由已经
停用，不能形成绕过网页审批的第二条账号激活路径。

管理网页的账号列表只显示存在上位机机器注册申请的账号，Docker启动管理员及CLI创建的
网页运维账号不会混入该列表。角色、授权截止时间和授权天数可在表格中联动编辑；保存后
服务器重新签发许可证。中止授权会立即禁止在线登录并撤销服务器侧有效许可证。由于真正
离线的电脑无法收到服务器撤销通知，已经下载的许可证在原截止时间前仍可能离线使用；若
业务要求即时撤销离线权限，需要另行采用定期联网校验策略。

忘记密码同样要求服务器在线：用户必须在注册时绑定的原电脑提交申请，网页管理员在
“密码重置审核”中批准或拒绝。批准后用户在上位机填写新密码，服务器只保存新的
Argon2id摘要，并撤销该账号已有登录会话；管理员网页不会接收或显示新密码。中止账号
授权会同时取消其未完成的密码重置申请，修改密码本身也不会恢复被中止的账号。

## 本地启动

在 `Cloud` 目录执行：

```powershell
# 只需执行一次；若 .env 已存在，脚本会拒绝覆盖
python .\scripts\generate_env.py

docker compose up -d --build
docker compose ps
docker compose logs -f api
```

入口：

- 管理网页：<http://127.0.0.1:8080>
- API 文档：<http://127.0.0.1:8080/docs>；
- 健康检查：<http://127.0.0.1:8080/api/v1/health>

管理员账号和随机初始密码位于 `Cloud/.env`：

```text
BOOTSTRAP_ADMIN_USERNAME
BOOTSTRAP_ADMIN_PASSWORD
```

不要发送或提交 `.env`。修改初始密码变量不会改变数据库中已经创建的管理员密码；正式版
可使用下面的容器内命令修改。

```powershell
# 交互式输入两次新密码，密码不会写入 PowerShell 历史
docker compose exec api python -m app.cli set-password admin

# 修改账号名称；重启不会重新创建旧 admin
docker compose exec api python -m app.cli rename-user admin new_admin

# 额外创建管理员，不覆盖已有账号
docker compose exec api python -m app.cli create-admin second_admin

# 停用临时或离职账号
docker compose exec api python -m app.cli set-status second_admin DISABLED
```

## 测试

```powershell
$env:PYTHONPATH=(Resolve-Path '.\CloudServer').Path
python -m unittest discover -s .\CloudServer\tests -p 'test_*.py' -v
```

## 数据安全

- MySQL 没有映射到 Windows 或公网端口，只能被内部 API 容器访问；
- MySQL 数据使用命名卷 `can-cloud_mysql-data` 持久化；
- `docker compose down` 不会删除数据；
- 不要执行 `docker compose down -v`，它会删除数据库卷；
- 烧录记录只保存 `key_id`/密钥指纹，禁止上传 AES/HMAC 原始密钥。

## 2026-08-14 管理权限与查询扩展

本阶段把网页管理权限与上位机设备权限彻底分离：

- `USER`：普通上位机用户；
- `DEVICE_ADMIN`：可使用上位机 App 切换功能的设备管理员；
- `WEB_ADMIN`：可管理上位机注册、授权和烧录记录的网页管理员；
- `SUPER_ADMIN`：初始 `admin` 超级管理员，额外负责网页管理员注册/找回密码审核和账号逻辑注销。

网页管理员注册与找回密码均采用“提交申请 → 超级管理员审核 → 原浏览器凭申请凭证查询/完成”的流程。密码只保存 Argon2id 摘要，审核页面不接收新密码。逻辑注销会保留账号名、烧录记录和审计关系，避免历史追溯断链；被注销账号名永久占用。

账号管理支持账号关键字、已授权/中止授权/已注销状态筛选。中止账号可左滑显示“激活”，超级管理员还会看到“注销”；激活只进入授权编辑状态，填写角色和期限并保存后才真正恢复账号。烧录记录支持操作人、STM32 UID、结果、北京时间范围和每页20条分页组合查询。

新注册或重新激活账号的默认授权时长为7个完整自然日；网页只显示和接收整数天数。

账号授权保存使用 `authorization_revision` 乐观锁。网页提交读取时的修订号，服务端通过带修订号条件的原子更新完成保存；如果其他管理员已经保存、中止或注销该账号，旧页面会收到 `ACCOUNT_VERSION_CONFLICT`（HTTP 409），不会覆盖新数据。

API测试入口为 `http://127.0.0.1:8080/docs`，OpenAPI定义为 `http://127.0.0.1:8080/openapi.json`。

数据库和 API 内部仍保存 UTC。网页与桌面端统一显示北京时间 `YYYY-MM-DD HH:mm:ss`，网页输入框使用显式 UTC+8 转换，不依赖浏览器所在时区，因此重复保存授权不会累计偏移8小时。
