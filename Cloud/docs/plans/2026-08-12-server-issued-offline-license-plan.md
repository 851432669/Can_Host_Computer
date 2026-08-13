# Server-Issued Offline License Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现服务器审批签发、机器绑定加密许可证、在线/离线双登录和本地优先数据同步。

**Architecture:** CloudServer 新增许可证领域模块和 `0003` 迁移；CloudAdminWeb 只负责审批与账号管理；CanPython_Cloud 使用独立 cloud_auth 模块管理机器密钥、领取凭证、许可证和登录。旧 CloudAuthAdmin 不进入新链路。

**Tech Stack:** FastAPI、SQLAlchemy 2、Alembic、MySQL 8.4、Ed25519、X25519、HKDF-SHA256、AES-256-GCM、PyQt6、SQLite、Docker Compose。

## Global Constraints

- 只修改 `Cloud/`，不得修改冻结的 Local 工程。
- 密码只保存 Argon2id 摘要，不保存或展示明文。
- 私钥不进入网页响应、日志和 MySQL 明文字段。
- 数据库只能通过 Alembic 升级，不删除现有 Docker 数据卷。
- 新模块必须有中文注释，保持单一职责和依赖方向。

---

### Task 1: 许可证密码学与服务器密钥

**Files:**
- Test: `Cloud/CloudServer/tests/test_license_crypto.py`
- Create: `Cloud/CloudServer/app/core/license_keys.py`
- Create: `Cloud/CloudServer/app/services/license_crypto.py`
- Modify: `Cloud/CloudServer/app/core/config.py`

**Interfaces:**
- Produces: `issue_encrypted_license(payload, machine_public_key_pem) -> bytes`
- Produces: `decrypt_license(blob, machine_private_key, signing_public_key) -> dict`

- [ ] 写许可证加密、篡改、错误电脑和过期的失败测试并验证 RED。
- [ ] 实现最小 Ed25519 + X25519 + HKDF + AES-GCM 代码并验证 GREEN。
- [ ] 将服务器签名私钥配置为 Docker secret 路径并运行全部测试。

### Task 2: 注册申请、一次性领取与数据库迁移

**Files:**
- Test: `Cloud/CloudServer/tests/test_registration_contract.py`
- Create: `Cloud/CloudServer/app/db/models/license.py`
- Create: `Cloud/CloudServer/app/repositories/licenses.py`
- Create: `Cloud/CloudServer/app/schemas/registration.py`
- Create: `Cloud/CloudServer/app/services/registration.py`
- Create: `Cloud/CloudServer/app/api/routes/registration.py`
- Create: `Cloud/CloudServer/migrations/versions/0003_server_licenses.py`

**Interfaces:**
- Produces: `POST /api/v1/registration/apply`
- Produces: `GET /api/v1/registration/{id}/status`
- Produces: `POST /api/v1/registration/{id}/claim`

- [ ] 写申请占用账号、摘要保存、错误凭证及一次性领取测试并验证 RED。
- [ ] 实现模型、仓储、业务服务和接口并验证 GREEN。
- [ ] 迁移现有数据库并确认 Alembic current 为 `0003_server_licenses`。

### Task 3: 网页审批与账号授权管理

**Files:**
- Test: `Cloud/CloudServer/tests/test_license_approval.py`
- Create: `Cloud/CloudServer/app/schemas/account_admin.py`
- Create: `Cloud/CloudServer/app/services/account_admin.py`
- Create: `Cloud/CloudServer/app/api/routes/account_admin.py`
- Modify: `Cloud/CloudAdminWeb/src/js/api.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`

**Interfaces:**
- Produces: `POST /api/v1/admin/registration/{id}/decision`
- Produces: `PATCH /api/v1/admin/users/{id}/authorization`

- [ ] 写拒绝不签发、批准按角色日期签发、调整日期产生新版许可证测试并验证 RED。
- [ ] 实现服务端审批和账号管理接口并验证 GREEN。
- [ ] 更新网页表格、审批表单和授权调整交互。

### Task 4: 上位机机器密钥、领取和双登录

**Files:**
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_license.py`
- Create: `Cloud/CanPython_Cloud/app/cloud_auth/machine_keys.py`
- Create: `Cloud/CanPython_Cloud/app/cloud_auth/license_store.py`
- Create: `Cloud/CanPython_Cloud/app/cloud_auth/license_service.py`
- Create: `Cloud/CanPython_Cloud/app/cloud_auth/api_client.py`
- Modify: `Cloud/CanPython_Cloud/app/gui/login_window.py`

**Interfaces:**
- Produces: `online_login(username, password) -> AuthSession`
- Produces: `offline_login(license_path=None) -> AuthSession`
- Produces: `apply_registration(...) -> PendingRegistration`
- Produces: `claim_when_approved(...) -> InstalledLicense`

- [ ] 写机器绑定、离线验签和过期测试并验证 RED。
- [ ] 实现密钥、许可证存储、API 客户端和业务服务并验证 GREEN。
- [ ] 登录 GUI 增加在线注册等待/下载、在线登录和离线登录入口。

### Task 5: 本地 Outbox 与 Docker 端到端验证

**Files:**
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_outbox.py`
- Create: `Cloud/CanPython_Cloud/app/sync/outbox.py`
- Create: `Cloud/CanPython_Cloud/app/sync/worker.py`
- Modify: `Cloud/compose.yaml`
- Modify: `Cloud/CloudServer/README.md`
- Modify: `Cloud/云端系统流程与Docker部署指南.md`

**Interfaces:**
- Produces: `enqueue(event_id, event_type, payload)`
- Produces: `sync_pending(api_client) -> SyncResult`

- [ ] 写断网保留、重启恢复、幂等确认测试并验证 RED。
- [ ] 实现 SQLite Outbox 和后台同步服务并验证 GREEN。
- [ ] `docker compose up -d --build` 后验证注册、审批、领取、在线/离线登录和补传全流程。

