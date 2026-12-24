@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1
if not errorlevel 1 goto run
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1
if not errorlevel 1 goto run

echo Нужен Python 3.9 или новее: https://www.python.org/downloads/
echo При установке отметьте "Add python.exe to PATH", затем запустите start.bat снова.
echo.
echo Python 3.9 or newer is required: https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" during setup, then run start.bat again.
pause
exit /b 1

:run
%PY% app.py
pause
