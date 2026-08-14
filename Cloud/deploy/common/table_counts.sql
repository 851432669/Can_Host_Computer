-- 输出“表名<TAB>精确行数”，供迁移前后完整性核对。
SET SESSION group_concat_max_len = 1048576;
SELECT GROUP_CONCAT(
    CONCAT(
        'SELECT ''', REPLACE(TABLE_NAME, '''', ''''''),
        ''' AS table_name, COUNT(*) AS row_count FROM `',
        REPLACE(TABLE_NAME, '`', '``'), '`'
    )
    ORDER BY TABLE_NAME SEPARATOR ' UNION ALL '
) INTO @count_sql
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE';
SET @count_sql = COALESCE(@count_sql, 'SELECT ''__EMPTY_SCHEMA__'', 0');
PREPARE count_statement FROM @count_sql;
EXECUTE count_statement;
DEALLOCATE PREPARE count_statement;
