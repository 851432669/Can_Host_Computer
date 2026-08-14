-- 输出当前数据库迁移版本，不输出表头。
SELECT version_num FROM alembic_version LIMIT 1;
