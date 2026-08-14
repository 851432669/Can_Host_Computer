<# 建立本机 8080 到 ECS 回环地址 8080 的安全 SSH 隧道。 #>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ServerHost,
    [string]$User = 'root',
    [string]$KeyPath = '',
    [ValidateRange(1, 65535)]
    [int]$SshPort = 22,
    [ValidateRange(1024, 65535)]
    [int]$LocalPort = 8080
)

$ErrorActionPreference = 'Stop'
$occupied = Get-NetTCPConnection -LocalPort $LocalPort -State Listen -ErrorAction SilentlyContinue
if ($occupied) {
    throw "本机端口 $LocalPort 已被占用，请先关闭本地 Cloud 容器或改用其他 LocalPort。"
}

$arguments = @(
    '-N', '-p', $SshPort,
    '-L', "127.0.0.1:${LocalPort}:127.0.0.1:8080",
    '-o', 'ExitOnForwardFailure=yes',
    '-o', 'ServerAliveInterval=30',
    '-o', 'ServerAliveCountMax=3'
)
if ($KeyPath) {
    if (-not (Test-Path -LiteralPath $KeyPath -PathType Leaf)) {
        throw "SSH 私钥不存在：$KeyPath"
    }
    $arguments += @('-i', (Resolve-Path $KeyPath).Path)
}
$arguments += "${User}@${ServerHost}"

Write-Host "隧道建立后请访问 http://127.0.0.1:$LocalPort" -ForegroundColor Cyan
Write-Host '保持此窗口打开；按 Ctrl+C 关闭隧道。'
& ssh @arguments
if ($LASTEXITCODE -ne 0) { throw "SSH 隧道异常退出，退出码：$LASTEXITCODE" }

