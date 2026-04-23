#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
if (-not (Test-Path (Join-Path $Root ".venv\Scripts\uvicorn.exe"))) {
    Write-Host "未找到虚拟环境。请在项目根目录执行：" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv" -ForegroundColor Cyan
    Write-Host "  .\.venv\Scripts\pip install -e `".[web]`"" -ForegroundColor Cyan
    exit 1
}
Set-Location $Root
$env:BEHIND_PROXY = "true"
Write-Host "监听 http://127.0.0.1:8080 （局域网请用本机 IP:8080）" -ForegroundColor Green
& (Join-Path $Root ".venv\Scripts\uvicorn.exe") @(
    "i2b.web.app:create_app",
    "--factory",
    "--host", "0.0.0.0",
    "--port", "8080"
)
