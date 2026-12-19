@echo off
cd /d "%~dp0"
title Work Rights Assistant
if not exist "app\main.py" goto :nodir
where pythonw >nul 2>&1 || goto :nopython
set "ERRLOG=%TEMP%\workright-startup.log"
if exist "%ERRLOG%" del /q "%ERRLOG%" >nul 2>&1
start "" /d "%~dp0" pythonw run.py 2>"%ERRLOG%"
exit /b 0

:nodir
echo [ERROR] app\main.py not found.
echo Run this file from inside the project folder.
pause
exit /b 1

:nopython
echo [ERROR] pythonw.exe not found in PATH.
echo Install Python 3.11 from python.org, tick "Add python.exe to PATH",
echo then run: python -m pip install -r requirements.txt
pause
exit /b 1
