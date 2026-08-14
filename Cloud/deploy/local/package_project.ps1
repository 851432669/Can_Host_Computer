<# 生成不含本地密码、数据库、私钥和构建缓存的 ECS 项目压缩包。 #>
[CmdletBinding()]
param(
    [string]$CloudRoot = '',
    [string]$OutputDirectory = ''
)

$ErrorActionPreference = 'Stop'
if (-not $CloudRoot) {
    $CloudRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
}
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $CloudRoot 'backups\packages'
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null

$timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$staging = Join-Path $OutputDirectory "staging_$timestamp"
$archive = Join-Path $OutputDirectory "can_cloud_server_$timestamp.zip"
New-Item -ItemType Directory -Path $staging | Out-Null

try {
    foreach ($directory in @('CloudServer', 'CloudAdminWeb', 'deploy', 'scripts')) {
        Copy-Item -LiteralPath (Join-Path $CloudRoot $directory) -Destination $staging -Recurse
    }
    foreach ($file in @('compose.yaml', '.env.example')) {
        Copy-Item -LiteralPath (Join-Path $CloudRoot $file) -Destination $staging
    }
    Get-ChildItem -LiteralPath $staging -Recurse -Directory |
        Where-Object { $_.Name -in @('__pycache__', '.pytest_cache', 'node_modules') } |
        Sort-Object FullName -Descending |
        Remove-Item -Recurse -Force
    Compress-Archive -Path (Join-Path $staging '*') -DestinationPath $archive -CompressionLevel Optimal
}
finally {
    $resolvedOutput = (Resolve-Path $OutputDirectory).Path
    $resolvedStaging = (Resolve-Path $staging -ErrorAction SilentlyContinue).Path
    if ($resolvedStaging -and $resolvedStaging.StartsWith($resolvedOutput, [System.StringComparison]::OrdinalIgnoreCase)) {
        Remove-Item -LiteralPath $resolvedStaging -Recurse -Force
    }
}

Write-Host "服务器项目包已生成：$archive" -ForegroundColor Green
