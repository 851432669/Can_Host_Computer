# Record Presets and Account Optimistic Lock Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 增加烧录记录快捷时间跨度，并用账号修订号阻止并发授权保存互相覆盖。

**Architecture:** 时间范围由前端纯函数计算并继续复用现有UTC查询参数。账号授权使用数据库条件UPDATE实现乐观锁，冲突通过统一业务错误返回409，网页刷新最新数据。

**Tech Stack:** JavaScript ES Modules、FastAPI、SQLAlchemy 2、Alembic、MySQL 8.4、Node test、Python unittest、Docker Compose。

## Global Constraints

- 只修改 `Cloud`，不修改冻结的 Local 版本。
- 所有用户可见时间使用北京时间，API和数据库继续使用UTC。
- 不删除或重建MySQL数据卷。
- 新增代码使用中文注释并保持分层。

---

### Task 1: 快捷时间范围

**Files:**
- Modify: `Cloud/CloudAdminWeb/src/js/date-range-selector.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages/records.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Modify: `Cloud/CloudAdminWeb/src/styles.css`
- Test: `Cloud/CloudAdminWeb/tests/date-range-selector.test.mjs`

**Interfaces:**
- Produces: `recentDateRange(days: number, now: Date): {startedFrom: string, startedTo: string}`

- [ ] 写入1/7/14/30天UTC边界失败测试。
- [ ] 运行测试并确认函数不存在导致失败。
- [ ] 实现纯函数和四个按钮，按钮点击后填充北京时间控件并立即查询。
- [ ] 运行全部网页测试和JS语法检查。

### Task 2: 账号修订号与条件更新

**Files:**
- Create: `Cloud/CloudServer/migrations/versions/0008_account_authorization_revision.py`
- Modify: `Cloud/CloudServer/app/db/models/user.py`
- Modify: `Cloud/CloudServer/app/schemas/users.py`
- Modify: `Cloud/CloudServer/app/schemas/account_admin.py`
- Modify: `Cloud/CloudServer/app/repositories/users.py`
- Modify: `Cloud/CloudServer/app/services/account_admin.py`
- Test: `Cloud/CloudServer/tests/test_account_optimistic_lock.py`

**Interfaces:**
- Consumes: `expected_revision: int` from authorization request.
- Produces: `authorization_revision: int` in account response.
- Produces: `UserRepository.update_authorization_if_revision(...) -> bool`.

- [ ] 写入首次保存成功、旧修订号冲突且数据不被覆盖的失败测试。
- [ ] 运行测试并确认模型/请求字段缺失导致失败。
- [ ] 增加迁移、模型字段和原子条件UPDATE；冲突返回 `ACCOUNT_VERSION_CONFLICT`/409。
- [ ] 运行账号测试和服务端全量测试。

### Task 3: 网页冲突处理与部署

**Files:**
- Modify: `Cloud/CloudAdminWeb/src/js/pages/accounts.js`
- Create: `Cloud/CloudAdminWeb/src/js/account-conflict.js`
- Test: `Cloud/CloudAdminWeb/tests/account-conflict.test.mjs`
- Modify: `Cloud/CloudServer/README.md`
- Modify: `Cloud/云端系统流程与Docker部署指南.md`

**Interfaces:**
- Produces: `isAccountVersionConflict(error): boolean`.

- [ ] 写入409错误码识别失败测试。
- [ ] 实现请求携带修订号、冲突提示和自动刷新。
- [ ] 更新中文文档。
- [ ] 执行前后端全量测试。
- [ ] 执行 `docker compose up -d --build api admin-web`，核对迁移head和健康状态。
