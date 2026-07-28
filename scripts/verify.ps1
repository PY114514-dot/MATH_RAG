param(
    [switch]$SkipFrontend
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "找不到项目 Python：$python。请先创建并安装 venv。"
}

Push-Location $root
try {
    Write-Host '[1/3] Python 语法检查'
    & $python -m compileall -q backend tests

    Write-Host '[2/3] Python 测试'
    & $python -m pytest -q tests

    if (-not $SkipFrontend) {
        $web = Join-Path $root 'web'
        if (-not (Test-Path (Join-Path $web 'node_modules'))) {
            throw '前端依赖缺失：请先在 web/ 下安装 npm 依赖，或传入 -SkipFrontend。'
        }
        Write-Host '[3/3] 前端生产构建'
        Push-Location $web
        try {
            npm run build
        } finally {
            Pop-Location
        }
    }
    Write-Host 'Harness verification passed.' -ForegroundColor Green
} finally {
    Pop-Location
}
