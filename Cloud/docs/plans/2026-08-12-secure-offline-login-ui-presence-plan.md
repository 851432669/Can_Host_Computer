# 安全离线登录、UI与在线状态实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 离线登录同时校验账号、密码和机器许可证，统一北京时间与程序内对话框，固定许可证安装目录，并让网页展示用户ONLINE/OFFLINE状态。

**Architecture:** 服务器许可证载荷新增独立的Argon2id离线密码摘要；客户端在解密验签后本地验证摘要。许可证文件统一由存储模块安装到固定目录。GUI对话框、时间格式和页面分别拆分；在线状态通过登录会话心跳与退出接口维护，网页只展示派生状态。

**Tech Stack:** Python、FastAPI、SQLAlchemy、PyQt6、Argon2id、Docker Compose、原生JavaScript。

## Global Constraints

- 仅修改Cloud版本，Local保持冻结。
- 源码运行时许可证固定保存到 `CanPython_Cloud\offline.canlic`；打包后固定保存到EXE同级的 `offline.canlic`。
- 数据库存UTC，界面显示北京时间 `YYYY-MM-DD HH:mm:ss`。
- 所有新增功能提供中文注释，按职责拆分文件。
- Docker迁移不得删除现有数据卷。

---

### Task 1: 许可证离线账号密码验证

**Files:**
- Create: `Cloud/CloudServer/app/services/offline_password.py`
- Modify: `Cloud/CloudServer/app/services/license_issuer.py`
- Modify: `Cloud/CloudServer/app/services/password_reset.py`
- Create: `Cloud/CanPython_Cloud/app/cloud_auth/offline_password.py`
- Modify: `Cloud/CanPython_Cloud/app/cloud_auth/license_service.py`
- Test: `Cloud/CloudServer/tests/test_offline_password.py`
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_license.py`

- [ ] 编写错误账号或密码不能离线登录的失败测试。
- [ ] 在许可证内加入独立Argon2id摘要并重新签名加密。
- [ ] 客户端解密后同时验证账号和密码。
- [ ] 忘记密码完成时重新签发并返回新版许可证。
- [ ] 运行服务器与客户端许可证测试。

### Task 2: 固定许可证路径与北京时间

**Files:**
- Create: `Cloud/CanPython_Cloud/app/cloud_auth/display.py`
- Modify: `Cloud/CanPython_Cloud/app/cloud_auth/license_store.py`
- Modify: `Cloud/CanPython_Cloud/app/cloud_auth/service.py`
- Modify: `Cloud/CanPython_Cloud/app/gui/cloud_login_window.py`
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_paths_and_time.py`

- [ ] 测试源码目录/EXE同级安装路径、导入复制和北京时间格式。
- [ ] 下载与导入统一安装到运行文件同级目录，目录不可写时明确报错。
- [ ] 文件选择器默认运行文件所在目录并记忆上次源目录。
- [ ] 所有授权时间转成无T/Z的北京时间。

### Task 3: 紧凑登录页面与统一对话框

**Files:**
- Create: `Cloud/CanPython_Cloud/app/gui/dialogs.py`
- Create: `Cloud/CanPython_Cloud/app/gui/pages/cloud_login_pages.py`
- Modify: `Cloud/CanPython_Cloud/app/gui/cloud_login_window.py`
- Test: `Cloud/CanPython_Cloud/tests/test_cloud_login_ui.py`

- [ ] 测试四个紧凑入口与离线账号密码必填。
- [ ] 用程序内样式对话框替代原生QMessageBox。
- [ ] 对话框支持确定、复制路径、打开目录。
- [ ] 登录错误统一为友好中文，不显示FastAPI结构。
- [ ] 优化注册和忘记密码页分组间距。

### Task 4: 网页在线状态

**Files:**
- Modify: `Cloud/CloudServer/app/db/models/session.py`
- Create: `Cloud/CloudServer/migrations/versions/0005_session_presence.py`
- Modify: `Cloud/CloudServer/app/services/auth.py`
- Modify: `Cloud/CloudServer/app/api/routes/auth.py`
- Modify: `Cloud/CloudServer/app/schemas/users.py`
- Modify: `Cloud/CloudAdminWeb/src/js/pages.js`
- Test: `Cloud/CloudServer/tests/test_presence.py`

- [ ] 测试退出后OFFLINE与心跳超时OFFLINE。
- [ ] 登录会话保存最后心跳，新增心跳和退出接口。
- [ ] 上位机在线会话定时心跳，退出时主动通知。
- [ ] 网页账号列表显示ONLINE/OFFLINE而非把授权状态当在线状态。

### Task 5: Docker与端到端验收

- [ ] 运行全部Python和Node测试。
- [ ] 重建Docker并迁移到0005。
- [ ] 实测在线登录、退出OFFLINE、新许可证离线账号密码登录。
- [ ] 检查源码目录/EXE同级许可证路径和容器健康状态。
