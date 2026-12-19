@echo off
cd /d "%~dp0"
title Work Rights Assistant - tests
set QT_QPA_PLATFORM=offscreen
echo ---------------------------------------------
echo Running 80 automated tests, expect 80 passed
echo ---------------------------------------------
python -m pytest -q
echo.
echo Strict acceptance run, real windows, 39 checks:
echo    python tools\acceptance.py
pause
