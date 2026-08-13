#!/bin/sh
set -eu

# 迁移成功后再初始化管理员，任何一步失败都不启动 API。
alembic upgrade head
python -m app.bootstrap
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
