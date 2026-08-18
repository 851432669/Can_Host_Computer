# CAN Cloud 简易部署说明

本文只保留当前项目最常用的部署步骤。

当前环境：

- 服务器：阿里云香港 ECS，Ubuntu 22.04
- 公网 IP：`47.76.120.44`
- 项目目录：`/opt/can-cloud`
- 公网地址：<https://cantestwisdom.abrdns.com>
- 服务组成：MySQL、Cloud API、管理网页、Caddy HTTPS

## 一、日常更新部署

### 1. 在本机生成服务器部署包

打开 Windows PowerShell：

```powershell
cd ".\Cloud"
powershell -ExecutionPolicy Bypass -File ".\deploy\local\package_project.ps1"
```

部署包生成在：

```text
.\Cloud\backups\packages
```

文件名类似：

```text
can_cloud_server_20260817_150000.zip
```

### 2. 上传部署包

把下面的文件名替换成刚刚生成的实际文件名：

```powershell
scp ".\Cloud\backups\packages\can_cloud_server_20260817_150000.zip" root@47.76.120.44:/root/
```


### 3. 在服务器更新并启动

SSH 登录服务器后执行：

```sh
cd /opt/can-cloud
unzip -o /root/can_cloud_server_20260817_150000.zip -d /opt/can-cloud

docker compose \
  -f compose.yaml \
  -f deploy/server/compose.server.yaml \
  up -d --build
```

这条命令会重新构建 API 和管理网页。MySQL 数据保存在 Docker 数据卷中，不会因为更新代码而丢失。

### 4. 检查部署结果

```sh
cd /opt/can-cloud

docker compose \
  -f compose.yaml \
  -f deploy/server/compose.server.yaml \
  ps

docker compose \
  -f compose.yaml \
  -f deploy/server/compose.server.yaml \
  logs --tail=100 api caddy

curl https://cantestwisdom.abrdns.com/api/v1/health
```

健康接口正常时应返回：

```json
{"status":"ok","database":"ok"}
```

然后打开：

```text
https://cantestwisdom.abrdns.com
```

## 二、常用维护命令

查看容器：

```sh
cd /opt/can-cloud
docker compose -f compose.yaml -f deploy/server/compose.server.yaml ps
```

查看 API 日志：

```sh
docker compose -f compose.yaml -f deploy/server/compose.server.yaml logs --tail=200 api
```

查看网页和 HTTPS 日志：

```sh
docker compose -f compose.yaml -f deploy/server/compose.server.yaml logs --tail=200 admin-web caddy
```

重新启动：

```sh
docker compose -f compose.yaml -f deploy/server/compose.server.yaml restart
```

停止服务但保留数据库：

```sh
docker compose -f compose.yaml -f deploy/server/compose.server.yaml stop
```

再次启动：

```sh
docker compose -f compose.yaml -f deploy/server/compose.server.yaml up -d
```

## 三、重要注意事项

不要执行：

```sh
docker compose down -v
```

其中 `-v` 会删除 MySQL 数据卷和 Caddy 证书卷。

服务器上必须保留以下内容：

```text
/opt/can-cloud/.env
/opt/can-cloud/secrets/license_private_key.pem
Docker 卷 can-cloud_mysql-data
```

部署包不包含 `.env`、数据库和许可证签名私钥，因此日常解压更新不会覆盖这些数据。

## 四、什么时候需要重新部署服务器

- 只修改 Cloud 上位机：不需要部署服务器，只重新打包 EXE。
- 修改 `CloudServer`：需要上传部署包并重新构建。
- 修改 `CloudAdminWeb`：需要上传部署包并重新构建。
- 修改数据库模型或 Alembic：需要重新部署，API 启动时会自动执行迁移。
- 只修改说明文档：不需要重新部署。
