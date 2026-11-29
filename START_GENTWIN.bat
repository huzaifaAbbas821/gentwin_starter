@echo off
rem GenTwin: start the whole platform (backend API + web frontend) and open it in the browser.
rem Double-click this file. Two windows open (backend, frontend): keep them open; close them to stop.
rem   Backend  : Flask API + XGBoost model + digital twin      http://127.0.0.1:8000
rem   Frontend : Next.js web app (manager and technician)       http://localhost:3000
rem Logins: manager@gentwin.pk / manager123 ; technicians e.g. imran@gentwin.pk / tech123
setlocal
cd /d "%~dp0"
title GenTwin launcher

set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"

where npm >nul 2>nul
if errorlevel 1 (
    echo Node.js is not installed. Install the LTS version from https://nodejs.org and run this file again.
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo First run: installing the frontend libraries ^(needs internet, a few minutes^)...
    pushd frontend
    call npm install --no-audit --no-fund --fetch-retries=6
    popd
)

start "GenTwin backend - keep open" cmd /k ""%PYEXE%" -W ignore scripts\13_run_backend.py"
start "GenTwin frontend - keep open" cmd /k "cd /d frontend && npm run dev"

echo Starting the backend and the frontend...
echo The first start builds the demo database (about 1 minute) and compiles the pages.
timeout /t 15 /nobreak >nul
start "" http://localhost:3000
echo.
echo GenTwin is running:  http://localhost:3000
echo Manager: manager@gentwin.pk / manager123     Technician: imran@gentwin.pk / tech123
echo To stop: close the two windows "GenTwin backend" and "GenTwin frontend".
pause
