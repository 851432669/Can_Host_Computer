# CAN升级授权与溯源服务器（本地原型）

该目录模拟未来云端服务。GUI只通过HTTP API访问服务，不能直接连接MySQL。

当前已经包含：

- Argon2id账号密码哈希、JWT访问令牌和可撤销刷新令牌；
- 注册、邮箱验证码、忘记密码和旧会话撤销；
- 组织、用户/角色、电脑、产品、STM32设备及独立设备密钥；
- 固件版本、App A/App B BIN上传、向量表和SHA256/CRC32检查；
- License和激活数据模型；
- 唯一升级任务、随机Nonce、144字节HMAC授权票据；
- 升级进度、完成/失败事件和审计日志。

## 1. Python环境

当前工程已在本机Python 3.14环境运行。安装依赖：

```powershell
cd D:\Work\July\7.22\Can\MySql
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. 创建MySQL数据库

安装并启动MySQL 8.x，将`mysql_setup.sql`中的`change_me`换成随机密码，然后使用MySQL管理员执行：

```powershell
mysql -u root -p < mysql_setup.sql
```

本机当前没有检测到MySQL服务或`mysql.exe`，需要先安装MySQL Server 8.x。

## 3. 配置密钥

复制配置模板：

```powershell
Copy-Item .env.example .env
python account.py generate-secrets
```

把输出的`JWT_SECRET`和`SERVER_KEK`填入`.env`，并同步修改`DATABASE_URL`中的数据库密码。

- `.env`已加入`.gitignore`，禁止提交；
- 用户密码只保存Argon2id哈希；
- AES/HMAC设备密钥使用`SERVER_KEK`通过AES-GCM加密后存入MySQL；
- `SERVER_KEK`丢失后无法解密设备密钥，必须安全备份。

## 4. 建表和管理员

```powershell
python account.py init
python account.py create-admin admin
python account.py set-email admin your_email@example.com
python account.py create-firmware V1.0.0 1000000
```

`init`会创建全部表，并加入默认组织、四种角色和`STM32F103CB_CAN`产品。

## 5. 启动服务

```powershell
python run_server.py
```

访问：

- API健康检查：<http://127.0.0.1:8000/health>
- Swagger接口文档：<http://127.0.0.1:8000/docs>
- OpenAPI定义：<http://127.0.0.1:8000/openapi.json>

服务只监听`127.0.0.1`。迁移云端后必须使用HTTPS、反向代理、防火墙和独立MySQL账号。

## 6. 主要API

```text
POST /api/auth/login
POST /api/auth/refresh
POST /api/auth/code
POST /api/auth/register
POST /api/auth/reset-password
GET  /api/auth/me

POST /api/devices
GET  /api/devices

POST /api/firmware
POST /api/firmware/{firmware_id}/artifacts
POST /api/firmware/{firmware_id}/approve

POST /api/upgrades/authorize
POST /api/upgrades/{job_uuid}/progress
POST /api/upgrades/{job_uuid}/complete
POST /api/upgrades/{job_uuid}/fail

GET  /api/audit
```

上传固件接口使用`multipart/form-data`，`slot`填写`A`或`B`，`file`选择对应BIN。服务器会检查：

- 文件大小为8～45056字节；
- App A复位入口属于`0x08008000..0x08012FFF`；
- App B复位入口属于`0x08013000..0x0801DFFF`；
- 同一版本必须同时有A/B文件才能审批。

## 授权票据

票据为固定144字节：112字节内容加32字节HMAC-SHA256。包含：

```text
协议版本、job_uuid、STM32 UID、固件SHA256、固件长度、
版本编号、目标槽、随机Nonce、签发/过期时间、升级counter、HMAC
```

账号、电脑和IP等信息保存在MySQL，通过`job_uuid`关联，不占用CAN票据空间。

## 当前边界

上位机普通BIN/HEX烧录已接入 `flash_records` 追溯记录：烧录前创建
`FLASHING` 记录，结束后回写 `SUCCEEDED` 或 `FAILED`。记录包含操作账号快照 `operator_username`、
CAN接口/通道/波特率、STM32 UID和硬件信息、烧录前后App版本、固件文件
大小/SHA256/CRC32、失败原因，并同时保存UTC时间和带 `+08:00` 的北京时间。

尚未做以下集成：

- GUI已经支持独立登录/注册/忘记密码页面、读取产品/设备/固件列表，
  并能通过STM32 UID匹配设备和建立普通烧录追溯记录；服务器授权票据仍未与CAN协议绑定；
- Boot已经支持读取STM32 96位UID、Flash容量、硬件版本和活动App版本；
- Boot尚未接收144字节授权票据和验证counter；
- License配额的API和强制扣减；
- TPM机器证书、HTTPS和云端部署；
- Alembic版本迁移脚本（原型当前使用SQLAlchemy `create_all`建表）。

下一阶段应先把GUI登录、设备注册和升级任务API接入，再扩展Boot票据验证，避免一次同时改变数据库、GUI和CAN协议。
