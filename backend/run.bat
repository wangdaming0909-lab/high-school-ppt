@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\uvicorn.exe" (
    echo 未找到虚拟环境 .venv
    echo 请在本窗口执行:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip.exe install -r requirements.txt
    pause
    exit /b 1
)

echo 启动高中课件 API: http://127.0.0.1:8010
echo 项目目录: %~dp0
".venv\Scripts\uvicorn.exe" app.main:app --reload --host 127.0.0.1 --port 8010
pause
