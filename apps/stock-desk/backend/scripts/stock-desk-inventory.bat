@echo off
setlocal

REM One double click: check, back up, take the inventory on a copy, show the result.
REM Everything is done and every Chinese sentence is printed by one_click_start.py.
REM This file does not update, install, or start the product. Keep it ASCII only.
REM Python is the one dev-up.bat already set up; nothing is synced here.
REM No "title" and no "pause" prompt: the screen shows only reviewed sentences.
set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" goto not_started

REM A bare file name keeps the tool folder name out of the window title.
pushd "%~dp0adr0049_inventory" 2>nul
if errorlevel 1 goto not_started
"%PY%" -I -B one_click_start.py 2>nul
set "RC=%errorlevel%"
popd
if "%RC%"=="0" goto done
if "%RC%"=="10" goto done

:not_started
set "RC=1"
echo [STOP] Inventory did not start. Do not update or open the product. Please send a screenshot of this window to Claude.

:done
pause >nul
exit /b %RC%
