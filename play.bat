@echo off
rem Starts Falling Sand. The first run on a new computer also installs what it needs into .venv.
rem Options are passed on, for example: play.bat --grains 120
setlocal
title Falling Sand
cd /d "%~dp0"

if exist ".venv\Lib\site-packages\moderngl" goto play

echo First run: setting up, this can take a minute...
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto nosetup
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto nosetup

:play
".venv\Scripts\python.exe" main.py --sample %*
if errorlevel 1 pause
exit /b

:nosetup
echo.
echo Setup failed. Falling Sand needs Python 3.9 or newer from https://www.python.org
echo and an internet connection the first time it runs.
pause
exit /b 1
