@echo off
rem GenTwin: run the 8-model comparison unattended (overnight). No internet and no Claude needed.
rem Double-click this file. If it stops (power cut, window closed), double-click it again: it continues.
rem When it is done, the results are in docs\model_comparison.md and data\processed\ml_model_comparison.csv
setlocal
cd /d "%~dp0"
title GenTwin - model comparison (keep this window open)

set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PYEXE%" goto run
where py >nul 2>nul
if %errorlevel%==0 (
    py -3.12 scripts\09c_run_overnight.py %*
    goto end
)
set "PYEXE=python"

:run
"%PYEXE%" scripts\09c_run_overnight.py %*

:end
echo.
echo Finished. Status: data\processed\ml_model_comparison_STATUS.txt
pause
