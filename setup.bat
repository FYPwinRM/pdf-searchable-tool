@echo off
cd /d "%~dp0"
setlocal
set "PY="
set "BUNDLED=C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe"
if exist "%BUNDLED%" (
    "%BUNDLED%" --version | findstr /R "3\.12" >nul && set "PY=%BUNDLED%"
)
if not defined PY (
    py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
)
if not defined PY (
    echo Python 3.12 is required but was not found.
    echo Install Python 3.12 from https://www.python.org/downloads/ and run this again.
    pause
    exit /b 1
)
echo Using Python: %PY%
if exist "venv" (
    echo Removing old environment...
    rmdir /s /q "venv"
)
echo Creating virtual environment...
%PY% -m venv --system-site-packages venv
if errorlevel 1 (
    echo Failed to create virtual environment.
    pause
    exit /b 1
)
echo Installing packages (requires internet, may take a few minutes)...
"venv\Scripts\python.exe" -m pip install --upgrade pip
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installation failed.
    pause
    exit /b 1
)
echo Setup complete. Double-click run.bat to start the tool.
pause
