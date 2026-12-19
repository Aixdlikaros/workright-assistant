@echo off
cd /d "%~dp0"
title Work Rights Assistant - build exe
echo Output: dist\WorkRightsAssistant.exe
python -m pip install -r requirements.txt
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name WorkRightsAssistant --icon assets\app.ico --add-data "app\content\data;app\content\data" run.py
echo.
echo Done. Check the dist folder.
pause
