<#
.SYNOPSIS
导出现有 Docker MySQL 数据、逐表计数、迁移版本和许可证签名私钥。

.DESCRIPTION
所有数据库命令均在 MySQL 容器内执行，密码从容器环境变量读取，不会写入
命令参数或迁移清单。脚本不会停止容器，也不会删除数据库卷。
#>
[CmdletBinding()]
param(
    [string]$CloudRoot = '',
    [string]$BackupRoot = ''
)

$ErrorActionPreference = 'Stop'
if (-not $CloudRoot) {
    $CloudRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
}
if (-not $BackupRoot) {
    $BackupRoot = Join-Path $CloudRoot 'backups\migrations'
}

$composeFile = Join-Path $CloudRoot 'compose.yaml'
$privateKey = Join-Path $CloudRoot 'secrets\license_private_key.pem'
$countSql = Join-Path $CloudRoot 'deploy\common\table_counts.sql'
$versionSql = Join-Path $CloudRoot 'deploy\common\alembic_version.sql'
foreach ($required in @($composeFile, $privateKey, $countSql, $versionSql)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "缺少必需文件：$required"
    }
}

$runningServices = @(& docker compose -f $composeFile ps --status running --services)
if ($LASTEXITCODE -ne 0 -or $runningServices -notcontains 'mysql') {
    throw '本地 MySQL 容器未运行，请先在 Cloud 目录执行 docker compose up -d mysql。'
}

$timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$bundleDir = Join-Path $BackupRoot "can_cloud_$timestamp"
New-Item -ItemType Directory -Path $bundleDir -Force | Out-Null

$containerFiles = @(
    '/tmp/can_cloud_migration_database.sql',
    '/tmp/can_cloud_table_counts.sql',
    '/tmp/can_cloud_table_counts.tsv',
    '/tmp/can_cloud_alembic_version.sql',
    '/tmp/can_cloud_alembic_version.txt'
)
& docker compose -f $composeFile exec -T mysql rm -f @containerFiles
if ($LASTEXITCODE -ne 0) { throw '清理容器临时文件失败。' }

& docker compose -f $composeFile cp $countSql 'mysql:/tmp/can_cloud_table_counts.sql'
if ($LASTEXITCODE -ne 0) { throw '复制表计数 SQL 到容器失败。' }
& docker compose -f $composeFile cp $versionSql 'mysql:/tmp/can_cloud_alembic_version.sql'
if ($LASTEXITCODE -ne 0) { throw '复制版本查询 SQL 到容器失败。' }

$dumpCommand = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqldump -uroot --single-transaction --quick --routines --triggers --events --no-tablespaces --set-gtid-purged=OFF --default-character-set=utf8mb4 --result-file=/tmp/can_cloud_migration_database.sql "$MYSQL_DATABASE"'
& docker compose -f $composeFile exec -T mysql sh -c $dumpCommand
if ($LASTEXITCODE -ne 0) { throw '数据库导出失败。' }

$countCommand = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE" < /tmp/can_cloud_table_counts.sql > /tmp/can_cloud_table_counts.tsv'
& docker compose -f $composeFile exec -T mysql sh -c $countCommand
if ($LASTEXITCODE -ne 0) { throw '逐表行数统计失败。' }

$versionCommand = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B "$MYSQL_DATABASE" < /tmp/can_cloud_alembic_version.sql > /tmp/can_cloud_alembic_version.txt'
& docker compose -f $composeFile exec -T mysql sh -c $versionCommand
if ($LASTEXITCODE -ne 0) { throw '读取 Alembic 版本失败。' }

$copies = @{
    '/tmp/can_cloud_migration_database.sql' = 'database.sql'
    '/tmp/can_cloud_table_counts.tsv' = 'table_counts.tsv'
    '/tmp/can_cloud_alembic_version.txt' = 'alembic_version.txt'
}
foreach ($source in $copies.Keys) {
    & docker compose -f $composeFile cp "mysql:$source" (Join-Path $bundleDir $copies[$source])
    if ($LASTEXITCODE -ne 0) { throw "复制导出文件失败：$source" }
}
Copy-Item -LiteralPath $privateKey -Destination (Join-Path $bundleDir 'license_private_key.pem')

& python (Join-Path $CloudRoot 'deploy\common\manifest.py') create $bundleDir
if ($LASTEXITCODE -ne 0) { throw '生成迁移清单失败。' }
& python (Join-Path $CloudRoot 'deploy\common\manifest.py') verify $bundleDir
if ($LASTEXITCODE -ne 0) { throw '迁移包自检失败。' }

# 导出文件已经安全复制到主机，删除容器中的临时明文副本。
& docker compose -f $composeFile exec -T mysql rm -f @containerFiles
if ($LASTEXITCODE -ne 0) {
    Write-Warning '迁移成功，但清理 MySQL 容器临时文件失败，请稍后手工检查 /tmp。'
}

Write-Host "`n迁移包已生成：$bundleDir" -ForegroundColor Green
Write-Host '该目录包含数据库和签名私钥，请勿通过聊天软件或明文网盘传输。'
