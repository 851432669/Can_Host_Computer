# CAN Cloud 阿里云 ECS 部署手册（SSH 隧道阶段）

本手册用于把当前电脑中的账号、授权、许可证和烧录记录完整迁移到阿里云香港 ECS。无域名阶段仅开放 SSH，不把网页、API 和数据库直接暴露到公网。

## 1. 网络和安全组

阿里云安全组入方向只保留：

- TCP 22：建议来源先限制为你的办公公网 IP；
- 不开放 3306、8000、8080；
- 暂时不开放 80、443。

服务器上的管理网页只监听 `127.0.0.1:8080`，外部电脑必须建立 SSH 隧道才能访问。

## 2. 本地生成迁移文件

在 Windows PowerShell 进入 `Cloud` 的上一级目录后执行：

```powershell
docker compose -f .\Cloud\compose.yaml up -d
.\Cloud\deploy\local\export_database.ps1
.\Cloud\deploy\local\package_project.ps1
```

执行成功后产生两类文件：

- `Cloud\backups\migrations\can_cloud_日期时间\`：数据库、逐表计数、迁移版本、签名私钥和清单；
- `Cloud\backups\packages\can_cloud_server_日期时间.zip`：不包含密码和私钥的服务器项目包。

迁移目录含许可证签名私钥，只允许通过 SSH/SCP 传输。不要发到聊天软件或普通网盘。

## 3. 首次登录 ECS 并安装 Docker

先通过阿里云控制台重置强密码或配置 SSH 密钥，然后连接：

```powershell
ssh <SSH用户>@<ECS公网IP>
```

服务器为 Ubuntu 22.04。若还未安装 Docker Engine，请按 Docker 官方 Ubuntu 文档安装 Docker Engine 和 Compose 插件：

<https://docs.docker.com/engine/install/ubuntu/>

安装后检查：

```sh
docker version
docker compose version
```

如果当前用户不是 root，需要加入 `docker` 组后重新登录，或者在本手册中的 Docker 命令前加 `sudo`。

## 4. 上传项目和迁移包

在 Windows PowerShell 执行，替换尖括号内容：

```powershell
scp .\Cloud\backups\packages\can_cloud_server_日期时间.zip <SSH用户>@<ECS公网IP>:~/
scp -r .\Cloud\backups\migrations\can_cloud_日期时间 <SSH用户>@<ECS公网IP>:~/
```

在 ECS 上执行：

```sh
sudo mkdir -p /opt/can-cloud
sudo chown -R "$USER":"$USER" /opt/can-cloud
sudo apt-get update
sudo apt-get install -y unzip curl
unzip ~/can_cloud_server_日期时间.zip -d /opt/can-cloud
cd /opt/can-cloud
sh deploy/server/prepare_server.sh
```

`prepare_server.sh` 会生成服务器专用 `.env`，不会覆盖已有配置。请立即安全保存 `.env` 中的 `BOOTSTRAP_ADMIN_PASSWORD`，并确保 `.env` 不通过聊天工具传输。

## 5. 导入本地数据库并启动服务

迁移包仍位于用户主目录时执行：

```sh
cd /opt/can-cloud
sh deploy/server/import_database.sh ~/can_cloud_日期时间
```

导入脚本会依次执行：

1. 校验所有文件的 SHA-256；
2. 启动服务器 MySQL；
3. 确认目标数据库为空；
4. 导入 SQL；
5. 安装原许可证签名私钥；
6. 核对逐表行数和 Alembic 版本；
7. 构建并启动 API、管理网页；
8. 再次核对 API 和数据库。

若目标库已有表或检测到导入标记，脚本会停止，不会自动覆盖。

## 6. 建立 SSH 隧道

服务器验证完成后，先停止本机旧 Cloud 容器以释放本机 8080。此操作不会删除本地数据库卷：

```powershell
docker compose -f .\Cloud\compose.yaml down
```

然后在单独的 PowerShell 窗口建立隧道：

```powershell
.\Cloud\deploy\local\open_ssh_tunnel.ps1 -ServerHost <ECS公网IP> -User <SSH用户>
```

使用 SSH 私钥时：

```powershell
.\Cloud\deploy\local\open_ssh_tunnel.ps1 -ServerHost <ECS公网IP> -User <SSH用户> -KeyPath D:\安全目录\ecs_key.pem
```

保持该窗口打开。随后访问：

- 管理网页：<http://127.0.0.1:8080>
- Swagger：<http://127.0.0.1:8080/docs>
- 云版上位机：服务器地址仍为 `http://127.0.0.1:8080`，可直接使用。

SSH 隧道仅用于部署和故障维护。公网发布后 `APP_ENV=production`，Swagger 自动关闭。

## 10. 公网域名与自动 HTTPS

当前默认公网域名为 `cantestwisdom.abrdns.com`。ClouDNS 根 A 记录必须指向 ECS 公网 IPv4，阿里云安全组开放 TCP 80、443，数据库和内部 API 端口仍保持关闭。

服务器 `.env` 可显式加入：

```text
PUBLIC_HOST=cantestwisdom.abrdns.com
```

启动公网入口：

```sh
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml up -d --build
docker compose -f compose.yaml -f deploy/server/compose.server.yaml logs --tail=100 caddy
```

Caddy 自动申请并续期公网证书，证书数据保存在 Docker 命名卷 `caddy-data`。不要使用 `docker compose down -v`，否则数据库和证书卷都会被删除。

发布成功后访问：

```text
https://cantestwisdom.abrdns.com
```

以后更换域名，只需修改服务器 `.env` 中的 `PUBLIC_HOST`，同步修改 DNS 后重建 Caddy 容器。

## 7. 日常运行

ECS 重启后 Docker 服务会根据 `restart: unless-stopped` 自动恢复。查看状态和日志：

```sh
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml ps
docker compose -f compose.yaml -f deploy/server/compose.server.yaml logs --tail=200 api
```

手动启动或停止（不删除数据卷）：

```sh
docker compose -f compose.yaml -f deploy/server/compose.server.yaml up -d
docker compose -f compose.yaml -f deploy/server/compose.server.yaml stop
```

不要执行带 `-v` 的 `docker compose down -v`，它会删除服务器数据库卷。

## 8. 验证迁移结果

在 ECS 上重新执行只读核验：

```sh
cd /opt/can-cloud
sh deploy/server/verify_deployment.sh ~/can_cloud_日期时间
```

再通过 SSH 隧道确认：

- 原账号可以在线登录；
- 账号授权起止时间正确；
- 原烧录记录数量和内容正确；
- 原许可证仍能离线登录；
- 新烧录记录可上传到 ECS。

确认一切正常后，本机旧数据库只作为离线备份，不再同时提供账号服务，避免本地和云端继续产生两套不同数据。

## 9. 回滚原则

迁移失败时不要删除本地备份，也不要删除本机 Docker 卷。停止 ECS 服务即可：

```sh
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml stop
```

关闭 SSH 隧道后重新启动本机 Cloud 服务即可临时回到本地环境：

```powershell
docker compose -f .\Cloud\compose.yaml up -d
```

本方案不自动执行任何数据卷删除操作。
