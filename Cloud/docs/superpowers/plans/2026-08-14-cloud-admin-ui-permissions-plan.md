# Cloud Admin UI, Permissions and Time Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 统一 Cloud/Local 登录视觉，修复北京时间漂移，并完成分层管理员权限、账号查询/生命周期和烧录记录组合查询。

**Architecture:** 保留单一 `users` 表，用明确角色和状态控制权限；网页管理员申请使用独立领域模块。所有持久化时间保持UTC，前端以纯函数显式完成UTC与北京时间输入互转。

**Tech Stack:** Python 3.13/3.14、FastAPI、SQLAlchemy、Alembic、MySQL 8.4、PyQt6、原生 ES Modules、Nginx、Docker Compose。

## Global Constraints

- 只修改 `Cloud`，不得修改 `Local/CanPython_Local`。
- 新增代码使用中文注释并按职责分文件。
- 不删除或重建 `mysql-data` 数据卷。
- 所有用户可见时间为北京时间 `YYYY-MM-DD HH:mm:ss`。
- 数据库/API内部继续保存UTC。
- 逻辑注销账号名永久保留。

---

### Task 1: 北京时间转换与授权漂移回归

**Files:**
- Modify: `Cloud/CloudAdminWeb/src/js/format.js`
- Modify: `Cloud/CloudAdminWeb/src/js/authorization-editor.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Test: `Cloud/CloudAdminWeb/tests/format.test.mjs`
- Test: `Cloud/CloudAdminWeb/tests/authorization-editor.test.mjs`

**Interfaces:**
- Produces: `utcIsoToBeijingInput(value: string): string`
- Produces: `beijingInputToUtcIso(value: string): string`

- [ ] 写失败测试：UTC `2026-08-14T00:00:00Z` 转为北京时间输入 `2026-08-14T08:00:00`，再转换回原UTC。
- [ ] 运行 `node --test tests/*.test.mjs`，确认旧实现因时区隐式解析失败。
- [ ] 实现显式UTC+8互转并替换账号授权保存中的 `new Date(input).toISOString()`。
- [ ] 运行网页测试，确认连续往返转换不漂移且显示格式统一。

### Task 2: 角色、超级管理员与逻辑删除数据模型

**Files:**
- Create: `Cloud/CloudServer/migrations/versions/0006_roles_soft_delete.py`
- Modify: `Cloud/CloudServer/app/db/models/user.py`
- Modify: `Cloud/CloudServer/app/bootstrap.py`
- Create: `Cloud/CloudServer/app/services/roles.py`
- Modify: `Cloud/CloudServer/app/api/dependencies.py`
- Modify: `Cloud/CloudServer/app/schemas/users.py`
- Test: `Cloud/CloudServer/tests/test_roles_and_soft_delete.py`

**Interfaces:**
- Produces: `is_web_admin(role)`, `is_super_admin(role)`, `license_role(role)`
- Produces: `SuperAdminUser` FastAPI dependency

- [ ] 写失败测试：四种角色权限互不串用，`DELETED` 永远不可登录。
- [ ] 运行测试确认当前 `ADMIN/OPERATOR` 模型无法满足断言。
- [ ] 添加迁移：已有初始 `admin` 转为 `SUPER_ADMIN`，机器注册管理员转为 `DEVICE_ADMIN`，增加逻辑删除字段。
- [ ] 更新依赖与登录服务，确保网页管理权限和设备App切换权限分离。
- [ ] 运行服务端测试。

### Task 3: 账号查询、中止、重新授权与逻辑注销

**Files:**
- Modify: `Cloud/CloudServer/app/repositories/users.py`
- Modify: `Cloud/CloudServer/app/services/account_admin.py`
- Modify: `Cloud/CloudServer/app/api/routes/users.py`
- Modify: `Cloud/CloudServer/app/schemas/account_admin.py`
- Test: `Cloud/CloudServer/tests/test_account_lifecycle.py`

**Interfaces:**
- `UserRepository.search_registered(username, status, include_deleted, offset, limit)`
- `AccountAdminService.soft_delete(public_id, super_admin)`

- [ ] 写失败测试：账号模糊搜索、状态过滤、普通管理员禁止注销、超级管理员逻辑注销、注销账号名仍占用。
- [ ] 运行测试确认失败原因是接口和字段不存在。
- [ ] 实现查询、状态筛选、逻辑注销、会话/许可证撤销与审计。
- [ ] 运行生命周期及全部服务端测试。

### Task 4: 烧录记录组合查询

**Files:**
- Modify: `Cloud/CloudServer/app/repositories/flash_records.py`
- Modify: `Cloud/CloudServer/app/services/flash_records.py`
- Modify: `Cloud/CloudServer/app/api/routes/flash_records.py`
- Test: `Cloud/CloudServer/tests/test_flash_record_filters.py`

**Interfaces:**
- Extends: `FlashRecordService.search(..., operator_username: str | None)`

- [ ] 写失败测试：操作人、UID、结果和UTC时间边界可组合过滤。
- [ ] 运行测试确认缺少操作人过滤。
- [ ] 实现大小写不敏感的操作人模糊搜索与组合过滤。
- [ ] 运行相关及全部服务端测试。

### Task 5: 网页管理员注册与找回密码后端

**Files:**
- Create: `Cloud/CloudServer/app/db/models/web_admin_application.py`
- Create: `Cloud/CloudServer/app/repositories/web_admin_applications.py`
- Create: `Cloud/CloudServer/app/schemas/web_admin_registration.py`
- Create: `Cloud/CloudServer/app/services/web_admin_registration.py`
- Create: `Cloud/CloudServer/app/api/routes/web_admin_registration.py`
- Create: `Cloud/CloudServer/migrations/versions/0007_web_admin_workflows.py`
- Modify: `Cloud/CloudServer/app/api/router.py`
- Test: `Cloud/CloudServer/tests/test_web_admin_workflows.py`

**Interfaces:**
- Public: apply/status/complete endpoints using one-time claim token.
- Super admin: registration decision and password reset decision endpoints.

- [ ] 写失败测试：申请后不能登录、普通管理员审批返回403、超级管理员批准后可完成流程、凭证一次性使用。
- [ ] 运行测试确认路由不存在。
- [ ] 实现独立表、仓储、服务、结构和路由；密码只保存Argon2id摘要。
- [ ] 运行工作流及全部服务端测试。

### Task 6: 管理网页权限导航、账号筛选和左滑操作

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/permissions.js`
- Create: `Cloud/CloudAdminWeb/src/js/swipe-actions.js`
- Create: `Cloud/CloudAdminWeb/src/js/date-range-selector.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Modify: `Cloud/CloudAdminWeb/src/styles.css`
- Modify: `Cloud/CloudAdminWeb/src/js/api.js`
- Modify: `Cloud/CloudAdminWeb/src/js/main.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Test: `Cloud/CloudAdminWeb/tests/permissions.test.mjs`
- Test: `Cloud/CloudAdminWeb/tests/swipe-actions.test.mjs`

**Interfaces:**
- `visibleNavigation(role): string[]`
- `attachSwipeActions(row, {canDelete, onActivate, onDelete})`

- [ ] 写失败测试：普通网页管理员无超级审核栏目和注销能力，超级管理员拥有；滑动距离限制且只暴露激活/注销。
- [ ] 运行测试确认模块不存在。
- [ ] 实现按角色生成导航、账号搜索与状态按钮、左滑交互、激活编辑和注销确认。
- [ ] 运行网页测试。

### Task 7: 管理网页烧录时间范围和操作人查询

**Files:**
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Modify: `Cloud/CloudAdminWeb/src/styles.css`
- Modify: `Cloud/CloudAdminWeb/src/js/api.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Test: `Cloud/CloudAdminWeb/tests/date-range-selector.test.mjs`

**Interfaces:**
- `records({uid, operator, status, startedFrom, startedTo, page, pageSize})`

- [ ] 写失败测试：时间范围摘要、北京时间转UTC查询参数、操作人参数和分页参数正确。
- [ ] 运行测试确认旧API不接受对象参数。
- [ ] 实现紧凑弹出式时间范围、操作人输入和后端分页。
- [ ] 运行网页测试。

### Task 8: 网页登录页管理员注册与密码重置界面

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/admin-auth-workflows.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Modify: `Cloud/CloudAdminWeb/src/styles.css`
- Modify: `Cloud/CloudAdminWeb/src/js/api.js`
- Modify: `Cloud/CloudAdminWeb/src/js/main.js`
- Test: `Cloud/CloudAdminWeb/tests/admin-auth-workflows.test.mjs`

**Interfaces:**
- `AdminWorkflowStore` 保存申请编号和领取凭证到浏览器localStorage。

- [ ] 写失败测试：申请凭证持久化、审核完成后清除、换浏览器无凭证不能改密码。
- [ ] 运行测试确认模块不存在。
- [ ] 实现登录/注册/找回密码页面切换及API调用。
- [ ] 运行网页测试。

### Task 9: Cloud 登录窗口视觉对齐 Local

**Files:**
- Create: `Cloud/CanPython_Cloud/app/gui/animated_background.py`
- Modify: `Cloud/CanPython_Cloud/app/gui/cloud_login_window.py`
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_login_ui.py`

**Interfaces:**
- `AnimatedGradientWidget` 只负责背景动画和窗口生命周期。
- `CloudLoginWindow` 保留现有服务层接口。

- [ ] 写失败测试：无边框固定尺寸、动态背景、三页Cloud流程和四个紧凑入口存在。
- [ ] 运行测试确认当前窗口不符合Local视觉结构。
- [ ] 从Local参考实现提取视觉组件到Cloud独立文件，重组Cloud登录页面但不复制Local业务逻辑。
- [ ] 运行Cloud上位机全部测试。

### Task 10: Docker迁移、端到端验收、文档和EXE

**Files:**
- Modify: `Cloud/scripts/verify_server_license_flow.py`
- Modify: `Cloud/CloudServer/README.md`
- Modify: `Cloud/云端系统流程与Docker部署指南.md`

**Interfaces:**
- Docker Compose services: `mysql`, `api`, `admin-web`.

- [ ] 运行服务端、网页、Cloud上位机全部自动测试。
- [ ] 执行 `docker compose up -d --build api admin-web`，确认迁移不删除数据卷且三容器健康。
- [ ] 验证授权时间重复保存不漂移、两级网页管理员权限、逻辑删除和组合查询。
- [ ] 更新文档并使用Cloud spec重新打包EXE，短暂启动验证无缺失模块。
