# 打包成绿色版（onedir），产物在 dist\knowledge_os\。
# 用法：powershell -ExecutionPolicy Bypass -File scripts\build.ps1 [-Zip]
[CmdletBinding()]
param(
    [switch]$Zip
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
$version = & $py -c "import sys; sys.path.insert(0, 'src'); import knowledge_os; print(knowledge_os.__version__)"
Write-Host "打包版本：$version"

Write-Host "== 清旧产物"
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist") { Remove-Item "dist" -Recurse -Force }

Write-Host "== PyInstaller"
& $py -m PyInstaller knowledge_os.spec -y
if ($LASTEXITCODE -ne 0) { throw "打包失败" }

$out = Join-Path $root "dist\knowledge_os"

Write-Host "== 许可文件挪到产物根目录"
# PyInstaller 6 把 datas 一律塞进 _internal\，用户翻不到；许可证要跟着 exe 摆在外面，
# 这样「附许可文本」这件事在压缩包里一眼可见（LGPL / BSD-3 / MIT 的分发义务）。
foreach ($item in @("LICENSE", "NOTICE", "licenses")) {
    $src = Join-Path $out "_internal\$item"
    if (-not (Test-Path -LiteralPath $src)) { throw "产物里缺少 $item：spec 的 datas 没生效？" }
    Move-Item -LiteralPath $src -Destination (Join-Path $out $item) -Force
}

Write-Host "== 产物：$out"
$files = Get-ChildItem $out -Recurse -File
$exe = Join-Path $out "knowledge_os.exe"
"  文件 {0} 个，合计 {1:N1} MB（exe 本体 {2:N1} MB）" -f `
    $files.Count, (($files | Measure-Object Length -Sum).Sum / 1MB), ((Get-Item $exe).Length / 1MB)

if ($Zip) {
    # 注意：变量名不能叫 $zip——PowerShell 变量不区分大小写，会与 [switch]$Zip 撞成同一个变量，
    # 给 switch 赋字符串直接抛 "Cannot convert value System.String to SwitchParameter"。
    $zipPath = Join-Path $root "dist\knowledge_os-$version-windows-x64.zip"
    Compress-Archive -Path (Join-Path $out "*") -DestinationPath $zipPath -Force
    $hash = (Get-FileHash $zipPath -Algorithm SHA256).Hash
    "SHA256  $hash" | Out-File ($zipPath -replace "\.zip$", "-SHA256.txt") -Encoding utf8
    Write-Host "== 压缩包：$zipPath"
    Write-Host "== SHA256：$hash"
}
