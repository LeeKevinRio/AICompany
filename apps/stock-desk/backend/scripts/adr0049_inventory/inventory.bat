@echo off
setlocal
title stock-desk inventory

REM One double click: check, back up, take the inventory on a copy, show the result.
REM Everything is done and every Chinese sentence is printed by one_click_start.py.
REM This file does not update, install, or start the product. Keep it ASCII only.
REM Python is the one dev-up.bat already set up; nothing is synced here.
set "PY=%~dp0..\..\.venv\Scripts\python.exe"
if not exist "%PY%" goto no_python

"%PY%" -I -B "%~dp0one_click_start.py" 2>nul
set "RC=%errorlevel%"
if "%RC%"=="0" goto done
if "%RC%"=="10" goto done

:no_python
set "RC=1"
echo [ERROR] Cannot run the inventory - do not update or open stock-desk, send a screenshot to Claude

:done
echo.
pause
exit /b %RC%
