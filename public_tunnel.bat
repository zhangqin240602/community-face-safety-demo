@echo off
setlocal
cd /d "%~dp0"

if not exist "cloudflared.exe" (
  echo [错误] 找不到 cloudflared.exe。
  echo 请从 https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/ 下载 Windows amd64 版本，放到本目录。
  exit /b 1
)

set "PYTHON_EXE=.venv311\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"

powershell -NoProfile -Command "$ok = Test-NetConnection 127.0.0.1 -Port 8501 -InformationLevel Quiet; if (-not $ok) { Start-Process -FilePath '%PYTHON_EXE%' -ArgumentList '-m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true' -WorkingDirectory '%~dp0' }"
timeout /t 8 /nobreak >nul

echo.
echo 公网临时链接将在下面输出。请复制 https:// 开头的地址发给同学。
echo 关闭此窗口后，公网链接会失效。
echo.
cloudflared.exe tunnel --url http://127.0.0.1:8501 --no-autoupdate
set "EXIT_CODE=%ERRORLEVEL%"
endlocal
exit /b %EXIT_CODE%
