@echo off
setlocal
cd /d "%~dp0"

echo ==============================================
echo   Regional Basis Dashboard - Windows Launcher
echo ==============================================

echo [1/4] Checking Python...
where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python was not found in PATH.
  echo Please install Python 3.10 or newer, then reopen this folder.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [2/4] Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 goto :error
) else (
  echo [2/4] Virtual environment already exists.
)

echo [3/4] Installing/updating required packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo [4/4] Starting website at http://127.0.0.1:8000
start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto :error
exit /b 0

:error
echo.
echo Startup failed. Please copy the error messages above when asking for help.
pause
exit /b 1
