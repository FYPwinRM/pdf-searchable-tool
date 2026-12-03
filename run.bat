@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\pythonw.exe" (
    echo Virtual environment not found. Please run setup.bat first.
    pause
    exit /b 1
)
"venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
if errorlevel 1 (
    echo The environment is not Python 3.12. Please delete the venv folder and run setup.bat again.
    pause
    exit /b 1
)
netstat -ano | findstr ":8787" | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo The tool is already running - opening it in your browser.
    start http://localhost:8787/
    timeout /t 3 >nul
    exit /b 0
)
start "" "venv\Scripts\pythonw.exe" _launch.py
echo Started. If nothing opens, check tool.log in this folder for errors.
timeout /t 3 >nul
exit /b 0
