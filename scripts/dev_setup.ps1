# 开发环境一键准备：建 .venv、按锁文件装依赖、装开发工具。
# 用法：powershell -ExecutionPolicy Bypass -File scripts\dev_setup.ps1
[CmdletBinding()]
param(
    [string]$Python = "python",
    [switch]$SkipTools
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    Write-Host "建虚拟环境 .venv ..."
    & $Python -m venv .venv
} else {
    Write-Host "已有 .venv，跳过创建"
}

$pip = Join-Path $root ".venv\Scripts\pip.exe"
$py = Join-Path $root ".venv\Scripts\python.exe"

Write-Host "按 requirements.lock 安装依赖（--no-deps，避免拉进 PySide6 元包 165MB）..."
& $pip install --no-deps -r requirements.lock

if (-not $SkipTools) {
    Write-Host "安装开发工具 ruff / pre-commit / pyinstaller ..."
    & $pip install ruff pre-commit pyinstaller
    & (Join-Path $root ".venv\Scripts\pre-commit.exe") install
}

Write-Host "冒烟：导入包并数一遍 handler"
$env:PYTHONPATH = Join-Path $root "src"
& $py -c "import knowledge_os; from knowledge_os.formats import handlers; print('版本', knowledge_os.__version__, '| handler', len(handlers()))"

Write-Host "完成。起界面：.venv\Scripts\python.exe run.py"
