@echo off
setlocal
cd /d "%~dp0"
if exist ".venv311\Scripts\python.exe" (
  ".venv311\Scripts\python.exe" -m streamlit run app.py %*
  goto finish
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m streamlit run app.py %*
  goto finish
)
if exist "%UserProfile%\AppData\Local\Programs\Python\Python311\python.exe" (
  "%UserProfile%\AppData\Local\Programs\Python\Python311\python.exe" -m streamlit run app.py %*
  goto finish
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3.11 -m streamlit run app.py %*
  goto finish
)
where python >nul 2>nul
if not errorlevel 1 (
  python -m streamlit run app.py %*
  goto finish
)
echo Python 3.11 or Streamlit was not found. See README.md for installation.
:finish
set "EXIT_CODE=%ERRORLEVEL%"
endlocal
exit /b %EXIT_CODE%
