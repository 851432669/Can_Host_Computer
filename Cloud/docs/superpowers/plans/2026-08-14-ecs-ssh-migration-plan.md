# 阿里云 ECS 部署与数据迁移实施计划

## 范围

只修改 `Cloud`。实现本地数据安全导出、迁移包校验、ECS 初始化、空库导入、部署核验和 SSH 隧道入口。

## 任务

1. 新建 `deploy/common/manifest.py`，负责生成与验证迁移清单；为摘要、表计数和路径安全编写单元测试。
2. 新建 `deploy/local/export_database.ps1`，从当前 Compose 的 MySQL 容器导出 SQL、表计数、Alembic 版本和签名私钥副本。
3. 新建 `deploy/local/package_project.ps1`，生成不包含本地密码、缓存、构建产物和备份的服务器代码包。
4. 新建 `deploy/server/compose.server.yaml`，保持 MySQL/API 不发布端口，管理网页仅绑定 `127.0.0.1:8080`。
5. 新建 `deploy/server/prepare_server.sh`，检查 Ubuntu、Docker、磁盘、内存、项目权限与必要文件。
6. 新建 `deploy/server/import_database.sh`，校验摘要、拒绝非空数据库、导入 SQL 并设置幂等标记。
7. 新建 `deploy/server/verify_deployment.sh`，检查容器健康、API、数据库表计数和 Alembic 版本。
8. 新建 `deploy/local/open_ssh_tunnel.ps1`，建立带保活和转发失败即退出的 SSH 隧道。
9. 更新 `.gitignore` 和中文部署说明。
10. 运行 Python 单元测试、PowerShell 语法检查、Shell 语法检查、Compose 配置检查和现有 Cloud 测试。

## 安全约束

- 不在命令行、日志、清单和文档中输出密码或私钥内容。
- 不自动删除本地或服务器数据卷。
- 目标库非空时停止导入。
- 备份和私钥只写入 Git 忽略目录。
- 阿里云安全组仅开放 SSH；Web、API 和数据库均通过 SSH 隧道访问。
