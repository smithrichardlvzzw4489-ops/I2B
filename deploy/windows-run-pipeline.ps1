#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path (Join-Path $Root ".venv\Scripts\i2b.exe"))) {
    Write-Host "未找到 .venv。请先创建虚拟环境并安装： pip install -e ." -ForegroundColor Yellow
    exit 1
}
Set-Location $Root
& (Join-Path $Root ".venv\Scripts\i2b.exe") @("run")
