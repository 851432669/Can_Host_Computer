#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "用法：sh deploy/server/verify_deployment.sh /迁移包目录" >&2
    exit 2
fi

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
BUNDLE_DIR=$(CDPATH= cd -- "$1" && pwd)
COMPOSE="docker compose -f compose.yaml -f deploy/server/compose.server.yaml"
cd "$ROOT_DIR"

for service in mysql api admin-web caddy; do
    $COMPOSE ps --status running --services | grep -qx "$service" || {
        echo "服务未运行：$service" >&2
        exit 1
    }
done

attempt=0
until curl --fail --silent --show-error http://127.0.0.1:8080/api/v1/health >/dev/null; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 30 ] || { echo "Cloud API 健康检查超时。" >&2; exit 1; }
    sleep 2
done

$COMPOSE cp deploy/common/table_counts.sql mysql:/tmp/can_cloud_table_counts.sql
$COMPOSE exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE" < /tmp/can_cloud_table_counts.sql > /tmp/can_cloud_verify_counts.tsv'
$COMPOSE cp mysql:/tmp/can_cloud_verify_counts.tsv deploy/state/server_table_counts.tsv
python3 deploy/common/manifest.py compare-counts "$BUNDLE_DIR" --actual-counts deploy/state/server_table_counts.tsv

echo "容器、API、迁移版本和数据库逐表行数均验证通过。"
