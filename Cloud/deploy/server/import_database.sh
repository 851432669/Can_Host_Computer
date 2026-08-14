#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "用法：sh deploy/server/import_database.sh /迁移包目录" >&2
    exit 2
fi

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
BUNDLE_DIR=$(CDPATH= cd -- "$1" && pwd)
COMPOSE="docker compose -f compose.yaml -f deploy/server/compose.server.yaml"
MARKER="$ROOT_DIR/deploy/state/database-imported.json"
cd "$ROOT_DIR"

[ -f .env ] || { echo "缺少 .env，请先运行 prepare_server.sh。" >&2; exit 1; }
[ ! -e "$MARKER" ] || { echo "检测到已完成导入标记，拒绝重复导入。" >&2; exit 1; }
python3 deploy/common/manifest.py verify "$BUNDLE_DIR"

$COMPOSE up -d mysql
attempt=0
until $COMPOSE exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqladmin ping -h 127.0.0.1 -uroot --silent' >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 60 ] || { echo "MySQL 健康检查超时。" >&2; exit 1; }
    sleep 2
done

TABLE_COUNT=$($COMPOSE exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE" -e "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()"')
TABLE_COUNT=$(printf '%s' "$TABLE_COUNT" | tr -d '\r\n ')
[ "$TABLE_COUNT" = "0" ] || {
    echo "目标数据库不是空库（已有 $TABLE_COUNT 张表），为防止覆盖已停止。" >&2
    exit 1
}

$COMPOSE cp "$BUNDLE_DIR/database.sql" mysql:/tmp/can_cloud_import.sql
$COMPOSE exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot "$MYSQL_DATABASE" < /tmp/can_cloud_import.sql'

# 许可证私钥与数据库分开安装，并限制为当前部署用户可读。
install -m 600 "$BUNDLE_DIR/license_private_key.pem" "$ROOT_DIR/secrets/license_private_key.pem"

$COMPOSE cp deploy/common/table_counts.sql mysql:/tmp/can_cloud_table_counts.sql
$COMPOSE exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE" < /tmp/can_cloud_table_counts.sql > /tmp/can_cloud_actual_counts.tsv'
$COMPOSE cp mysql:/tmp/can_cloud_actual_counts.tsv deploy/state/server_table_counts.tsv
python3 deploy/common/manifest.py compare-counts "$BUNDLE_DIR" --actual-counts deploy/state/server_table_counts.tsv

$COMPOSE cp deploy/common/alembic_version.sql mysql:/tmp/can_cloud_alembic_version.sql
$COMPOSE exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE" < /tmp/can_cloud_alembic_version.sql' | tr -d '\r' > deploy/state/server_alembic_version.txt
if ! cmp -s "$BUNDLE_DIR/alembic_version.txt" deploy/state/server_alembic_version.txt; then
    echo "Alembic 版本与迁移包不一致，已停止启动业务服务。" >&2
    exit 1
fi

$COMPOSE up -d --build api admin-web caddy
sh deploy/server/verify_deployment.sh "$BUNDLE_DIR"
cp "$BUNDLE_DIR/manifest.json" "$MARKER"
chmod 600 "$MARKER"
echo "数据库迁移和 Cloud 服务启动成功。"
