@echo off
chcp 65001 >nul
setlocal

REM ============ 检查 Ollama ============
echo [1/3] 检查 Ollama ...
curl -s -o nul -w "  HTTP %%{http_code}\n" http://localhost:11434/api/tags 2>nul
if errorlevel 1 (
    echo [WARN] Ollama 未运行！请先启动 Ollama 服务。
    echo        下载: https://ollama.com/download
    echo.
) else (
    echo [OK] Ollama 正在运行
)

REM ============ 检查 bge-m3 模型 ============
echo.
echo [2/3] 检查 bge-m3 模型 ...
ollama list 2>nul | findstr /C:"bge-m3" >nul
if errorlevel 1 (
    echo [INFO] 拉取 bge-m3 模型（首次需要下载 ~600MB）...
    ollama pull bge-m3
) else (
    echo [OK] bge-m3 已安装
)

REM ============ 启动 API ============
echo.
echo [3/3] 启动 API ...
call "%~dp0start_api.bat"
