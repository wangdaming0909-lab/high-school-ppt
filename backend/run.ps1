# 始终在「本脚本所在目录」启动，避免在 test4.0 等其它目录误运行报 No module named 'app'
Set-Location $PSScriptRoot

if (-not (Test-Path ".\.venv\Scripts\uvicorn.exe")) {
    Write-Host "未找到 .\.venv\Scripts\uvicorn.exe" -ForegroundColor Red
    Write-Host "请在本目录执行: python -m venv .venv" -ForegroundColor Yellow
    Write-Host "然后: .\.venv\Scripts\pip.exe install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}

Write-Host "启动高中课件 API: http://127.0.0.1:8010  （项目目录: $PSScriptRoot）" -ForegroundColor Green
& .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8010
