# 单独构建 Local；正式同步发布请使用根目录 RELEASING.md 中的 release 命令。
param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
& $Python (Join-Path $taskRoot 'Tools/ReleaseManager/cli.py') build local
if ($LASTEXITCODE -ne 0) { throw 'Local 打包失败，请检查输出；不会覆盖旧版本。' }
