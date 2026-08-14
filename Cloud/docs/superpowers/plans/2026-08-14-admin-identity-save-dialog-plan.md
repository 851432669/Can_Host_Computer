# 管理员身份显示与保存成功提示 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 简化管理员身份显示，并在账号授权保存成功后显示统一确认框。

**Architecture:** 将身份文字映射与消息框行为拆成两个小模块，入口和账号页面只负责编排。成功提示发生在保存请求及列表刷新均完成之后。

**Tech Stack:** 原生 JavaScript ES Modules、HTML、CSS、Node test、Docker Compose。

## Global Constraints

- 只修改 `Cloud`，不得修改冻结的 Local 版本。
- 页面标题下只显示用户名。
- 总览只显示“超级管理员”或“网页管理员”。
- 保存成功提示必须点击“确定”关闭。

---

### Task 1: 身份显示格式化

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/admin-identity.js`
- Modify: `Cloud/CloudAdminWeb/src/js/main.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Test: `Cloud/CloudAdminWeb/tests/admin-identity.test.mjs`

**Interfaces:**
- Produces: `adminUsername(user): string`、`adminRoleLabel(role): string`

- [ ] 先写用户名与两种角色映射测试并确认失败。
- [ ] 实现最小格式化模块，入口改用该模块。
- [ ] 将总览标签由“当前账号”改为“当前角色”，运行测试确认通过。

### Task 2: 保存成功消息框

**Files:**
- Create: `Cloud/CloudAdminWeb/src/js/message-dialog.js`
- Modify: `Cloud/CloudAdminWeb/src/js/pages/accounts.js`
- Modify: `Cloud/CloudAdminWeb/src/index.html`
- Modify: `Cloud/CloudAdminWeb/src/styles.css`
- Test: `Cloud/CloudAdminWeb/tests/message-dialog.test.mjs`

**Interfaces:**
- Produces: `createMessageDialog(elements)`，返回 `show(options)` 与 `hide()`。

- [ ] 先写消息框打开、显示成功文案和点击确定关闭的测试并确认失败。
- [ ] 实现通用消息框及其 HTML/CSS。
- [ ] 账号保存并刷新成功后调用 `show({title: "修改成功", message: "账号授权信息已保存。"})`。
- [ ] 运行全部前端测试和语法检查。

### Task 3: 容器验证

**Files:**
- Verify: `Cloud/compose.yaml`

- [ ] 重建 `admin-web` 容器。
- [ ] 确认管理网页和 `/docs` 均返回 HTTP 200。
