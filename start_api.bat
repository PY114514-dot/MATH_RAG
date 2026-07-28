@echo off
chcp 65001 >nul
setlocal

REM ============ 切换到脚本所在目录 ============
cd /d "%~dp0\.."

REM ============ 激活虚拟环境（如果存在）============
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
)

REM ============ 端口检查 ============
set API_PORT=%API_PORT%
if "%API_PORT%"=="" set API_PORT=8000
netstat -ano | findstr ":%API_PORT% " | findstr "LISTENING" >nul
if not errorlevel 1 (
    echo [ERROR] 端口 %API_PORT% 已被占用！
    echo         1) 杀掉占用进程:  netstat -ano ^| findstr ":%API_PORT% "
    echo         2) 或换端口启动:    set API_PORT=8001 ^&^& start_api.bat
    echo.
    pause
    exit /b 1
)

REM ============ 设置默认环境变量 ============
if "%DEEPSEEK_API_KEY%"=="" (
    echo [WARN] DEEPSEEK_API_KEY 未设置，对话功能将降级为"直接返回检索结果"。
    echo        请在启动前设置：  set DEEPSEEK_API_KEY=sk-xxx
    echo.
)

REM ============ 启动 uvicorn ============
set PYTHONIOENCODING=utf-8
echo [INFO] 启动 MATH_RAG API at http://127.0.0.1:%API_PORT%
echo [INFO] 前端:  http://127.0.0.1:%API_PORT%/
echo [INFO] API 文档: http://127.0.0.1:%API_PORT%/docs
echo.

python -m backend.api

pause
