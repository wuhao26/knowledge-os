# 跑一遍该跑的东西：静态检查 → 架构自检 → 全量回归。
# 用法：powershell -ExecutionPolicy Bypass -File scripts\test.ps1 [-Jobs 1] [-Filter search]
[CmdletBinding()]
param(
    [int]$Jobs = 1,
    [string]$Filter = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
$ruff = Join-Path $root ".venv\Scripts\ruff.exe"
$env:QT_QPA_PLATFORM = "offscreen"
$env:PYTHONPATH = Join-Path $root "src"

if (Test-Path $ruff) {
    Write-Host "== ruff check"
    & $ruff check src tests run.py scripts
    if ($LASTEXITCODE -ne 0) { throw "静态检查未通过" }
} else {
    Write-Host "== 跳过 ruff（未安装：pip install ruff）"
}

Write-Host "== 架构自检"
& $py scripts\check_arch.py
if ($LASTEXITCODE -ne 0) { throw "架构检查未通过" }

Write-Host "== 全量回归（--jobs $Jobs）"
if ($Filter) {
    & $py tests\ci.py --skip-lock --jobs $Jobs -k $Filter
} else {
    & $py tests\ci.py --skip-lock --jobs $Jobs
}
exit $LASTEXITCODE
