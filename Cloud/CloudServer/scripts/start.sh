#!/bin/sh
set -eu

# 私钥在宿主机保持root专用权限；容器启动时由root复制到容器内部，
# 再把副本只授权给低权限cancloud用户，避免业务进程以root身份运行。
SOURCE_LICENSE_KEY="${LICENSE_SIGNING_PRIVATE_KEY:-/run/secrets/license_private_key.pem}"
RUNTIME_SECRET_DIR="/service/runtime-secrets"
RUNTIME_LICENSE_KEY="$RUNTIME_SECRET_DIR/license_private_key.pem"
install -d -m 0700 -o cancloud -g cancloud "$RUNTIME_SECRET_DIR"
install -m 0400 -o cancloud -g cancloud "$SOURCE_LICENSE_KEY" "$RUNTIME_LICENSE_KEY"
export LICENSE_SIGNING_PRIVATE_KEY="$RUNTIME_LICENSE_KEY"

# 私钥、迁移和管理员初始化全部成功后才启动API，避免运行时签发许可证才暴露500。
exec gosu cancloud sh -c '
python -c "from app.core.license_keys import license_private_key; license_private_key()"
alembic upgrade head
python -m app.bootstrap
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
'
