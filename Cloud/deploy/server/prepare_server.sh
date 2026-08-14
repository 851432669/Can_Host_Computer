#!/bin/sh
set -eu

# 首次部署检查：不安装软件、不修改防火墙，只准备工程配置。
ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$ROOT_DIR"

command -v docker >/dev/null 2>&1 || {
    echo "未安装 Docker Engine，请先按 deploy/README.md 安装。" >&2
    exit 1
}
docker compose version >/dev/null 2>&1 || {
    echo "未安装 Docker Compose 插件。" >&2
    exit 1
}
command -v python3 >/dev/null 2>&1 || {
    echo "未安装 python3，无法执行迁移清单校验。" >&2
    exit 1
}

AVAILABLE_KB=$(df -Pk "$ROOT_DIR" | awk 'NR==2 {print $4}')
if [ "${AVAILABLE_KB:-0}" -lt 5242880 ]; then
    echo "警告：项目磁盘剩余空间少于 5 GiB。" >&2
fi

if [ ! -f .env ]; then
    python3 scripts/generate_env.py
    echo "已生成服务器专用 .env，请立即离线保存其中的管理员初始密码。"
fi
chmod 600 .env
mkdir -p secrets deploy/state
chmod 700 secrets deploy/state

docker compose -f compose.yaml -f deploy/server/compose.server.yaml config --quiet
echo "服务器环境检查通过。"

