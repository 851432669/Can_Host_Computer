# 独立查看器构建入口；私钥仍为单独的管理员文件，不内嵌到 EXE。
param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
& $Python (Join-Path $taskRoot 'Tools/ReleaseManager/cli.py') build viewer
if ($LASTEXITCODE -ne 0) { throw '查看器打包失败，请检查输出；不会覆盖旧版本。' }
