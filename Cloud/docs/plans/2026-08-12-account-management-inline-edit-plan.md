# 云端账号管理行内编辑实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 修复Cloud上位机退出回调崩溃，并让管理网页只管理上位机注册账号，支持角色、截止时间、授权天数联动编辑和中止授权。

**Architecture:** 上位机认证门面提供稳定的生命周期接口。服务器以注册申请表作为账号来源过滤条件，授权时长由起止时间派生而不重复持久化；中止授权由独立服务方法完成账号禁用和许可证撤销。网页把日期/天数联动封装到独立模块，页面渲染只负责绑定控件和调用API。

**Tech Stack:** Python 3.13/3.14、FastAPI、SQLAlchemy、PyQt6、原生ES Modules、Docker Compose。

## Global Constraints

- 仅修改 `Cloud`，不修改已冻结的Local版本。
- 中文注释；不同职责放入不同文件。
- 不保存第二份授权天数字段，避免数据不一致。
- `docker compose down` 不使用 `-v`，保留MySQL数据卷。

---

### Task 1: 修复Cloud认证服务生命周期

**Files:**
- Modify: `Cloud/CanPython_Cloud/app/cloud_auth/service.py`
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_auth_lifecycle.py`

**Interfaces:**
- Produces: `CloudAuthenticationService.close() -> None`

- [ ] 编写调用 `close()` 不报错的失败测试。
- [ ] 运行测试确认因方法缺失失败。
- [ ] 增加幂等空实现，保留未来HTTP会话清理扩展点。
- [ ] 运行Cloud客户端测试。

### Task 2: 上位机注册账号筛选与授权中止

**Files:**
- Modify: `Cloud/CloudServer/app/repositories/users.py`
- Modify: `Cloud/CloudServer/app/services/account_admin.py`
- Modify: `Cloud/CloudServer/app/api/routes/users.py`
- Modify: `Cloud/CloudServer/app/schemas/users.py`
- Test: `Cloud/CloudServer/tests/test_account_management.py`

**Interfaces:**
- Produces: `list_registered()`、`count_registered()`、`revoke_authorization()`。
- Produces: 用户响应中的 `authorization_duration_days`。

- [ ] 编写注册账号过滤、时长计算与中止授权测试。
- [ ] 运行测试确认缺少接口而失败。
- [ ] 用注册申请存在性过滤账号列表。
- [ ] 在响应中派生授权天数。
- [ ] 增加中止授权API，设置 `DISABLED` 并撤销有效许可证。
- [ ] 运行服务器测试。

### Task 3: 网页行内联动编辑

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/authorization-editor.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Modify: `Cloud/CloudAdminWeb/src/js/api.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Modify: `Cloud/CloudAdminWeb/src/css/app.css`
- Test: `Cloud/CloudAdminWeb/tests/authorization-editor.test.mjs`

**Interfaces:**
- Produces: 日期转本地输入、天数计算、按天数重算截止时间函数。
- Consumes: `PATCH /admin/users/{id}/authorization` 与 `POST /admin/users/{id}/revoke`。

- [ ] 编写日期与天数双向计算失败测试。
- [ ] 实现无DOM依赖的授权编辑计算模块。
- [ ] 将账号表替换为角色下拉、截止时间输入、天数输入、保存和中止按钮。
- [ ] 中止账号行显示浅红背景，保存成功后刷新数据。
- [ ] 运行Node语法和逻辑测试。

### Task 4: Docker同步与端到端验证

**Files:**
- Modify: `Cloud/CloudServer/README.md`

- [ ] 更新中止授权及离线撤销边界说明。
- [ ] 运行Python、Node全部回归测试。
- [ ] 执行 `docker compose up -d --build`，不删除数据卷。
- [ ] 验证容器健康、OpenAPI路由及网页HTTP 200。
