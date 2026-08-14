# 管理网页智能自动刷新 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 登录后每 15 秒安全刷新当前页面，且不覆盖账号页面未保存的修改。

**Architecture:** 使用无 DOM 依赖的调度器控制周期和请求互斥，使用独立脏状态对象保护账号编辑。入口模块仅选择当前页面加载器并响应登录、退出和页面切换。

**Tech Stack:** 原生 JavaScript ES Modules、Node test、Docker Compose。

## Global Constraints

- 自动刷新周期固定为 15000 毫秒。
- 不显示倒计时或刷新秒数。
- 只修改 Cloud，不修改 Local。
- 页面隐藏、请求执行中或账号存在未保存修改时不得产生破坏性刷新。

---

### Task 1: 自动刷新调度器

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/auto-refresh.js`
- Test: `Cloud/CloudAdminWeb/tests/auto-refresh.test.mjs`

**Interfaces:**
- Produces: `createAutoRefresh({intervalMs, refresh, shouldRefresh, onError, schedule, cancel})`，返回 `start()`、`stop()`、`reset()`。

- [ ] 编写 15 秒调度、暂停、重置以及刷新完成前不安排下一轮的失败测试。
- [ ] 运行测试，确认因模块不存在而失败。
- [ ] 实现最小调度器并运行测试确认通过。

### Task 2: 账号未保存状态

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/dirty-state.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages/accounts.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Test: `Cloud/CloudAdminWeb/tests/dirty-state.test.mjs`

**Interfaces:**
- Produces: `createDirtyState()`；账号页面导出 `hasDirtyAccountEdits()`。

- [ ] 编写标记、查询和清除状态的失败测试。
- [ ] 实现状态模块，账号编辑事件标记状态，列表成功渲染后清除状态。
- [ ] 运行测试确认通过。

### Task 3: 页面调度编排

**Files:**
- Modify: `Cloud/CloudAdminWeb/src/js/main.js`

**Interfaces:**
- Consumes: `createAutoRefresh()`、`hasDirtyAccountEdits()` 和现有页面加载函数。

- [ ] 将健康检查封装为可重复调用函数。
- [ ] 跟踪当前页面，自动刷新时只调用当前加载器；账号脏状态时跳过账号加载器。
- [ ] 登录成功启动调度，退出停止，页面切换后重置 15 秒周期。
- [ ] 运行全部前端测试和 JavaScript 语法检查。

### Task 4: Docker 验证

**Files:**
- Verify: `Cloud/compose.yaml`

- [ ] 重建 `admin-web` 容器。
- [ ] 确认管理网页和 Swagger 返回 HTTP 200。
