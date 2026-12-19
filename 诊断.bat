@echo off
cd /d "%~dp0"
setlocal
set "LOG=%~dp0startup-diag.txt"
echo ==== Work Rights Assistant startup diagnosis ==== > "%LOG%"
echo date: %DATE% %TIME% >> "%LOG%"
echo dir : %CD% >> "%LOG%"
echo. >> "%LOG%"
echo [1] python >> "%LOG%"
where python >> "%LOG%" 2>&1
python --version >> "%LOG%" 2>&1
echo. >> "%LOG%"
echo [2] dependencies >> "%LOG%"
python -c "import PySide6, sqlalchemy; print('PySide6', PySide6.__version__, 'SQLAlchemy', sqlalchemy.__version__)" >> "%LOG%" 2>&1
echo. >> "%LOG%"
echo [3] data dir >> "%LOG%"
echo %LOCALAPPDATA%\WorkRightsAssistant >> "%LOG%"
if exist "%LOCALAPPDATA%\WorkRightsAssistant\workright.db" (echo db exists >> "%LOG%") else (echo db not created yet >> "%LOG%")
echo. >> "%LOG%"
echo [4] import test >> "%LOG%"
python -c "import app.main; print('import app.main ok')" >> "%LOG%" 2>&1
echo. >> "%LOG%"
echo [5] live launch test, wait 8s >> "%LOG%"
start "" /d "%~dp0" pythonw run.py 2>"%TEMP%\workright-startup.log"
timeout /t 8 /nobreak >nul
tasklist /fi "imagename eq pythonw.exe" >> "%LOG%" 2>&1
echo. >> "%LOG%"
echo [6] startup error log >> "%LOG%"
if exist "%TEMP%\workright-startup.log" (type "%TEMP%\workright-startup.log" >> "%LOG%" 2>&1) else (echo no error log >> "%LOG%")
echo. >> "%LOG%"
echo ==== end ==== >> "%LOG%"
echo.
echo Diagnosis written to: %LOG%
echo.
type "%LOG%"
echo.
pause
